from __future__ import annotations
import json
import os
import re
import uuid
from pathlib import Path
from fastapi import FastAPI,File,Form,UploadFile,Header,Request
from starlette.exceptions import HTTPException
from fastapi.responses import JSONResponse,Response,FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from .engine import ContractError
from .store import Store
from .images import import_dataset,fixture_dataset,MAX_COMPRESSED,MAX_JSON
from .service import create_suite,review_variant,freeze_suite,configuration,import_predictions,fixture_predictions,enqueue_comparison,export_bundle

def create_app(root=None):
    store=Store(root or os.environ.get("FAILURELOOP_DATA","data"))
    app=FastAPI(title="FAILURELOOP",version="0.1.0")
    app.state.store=store

    @app.middleware("http")
    async def request_metadata(request:Request,call_next):
        request.state.request_id=uuid.uuid4().hex
        # Binding to loopback alone is not enough for browser safety: the
        # Host header must be a loopback authority before trusting base_url.
        # This prevents an untrusted web origin from naming the same local
        # server through a different hostname.
        hosts=request.headers.getlist("host")
        match=re.fullmatch(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::([0-9]{1,5}))?",
                           hosts[0],flags=re.IGNORECASE) if len(hosts)==1 else None
        if not match or (match[1] is not None and not 1<=int(match[1])<=65535):
            return JSONResponse({"code":"HOST_REJECTED","message":"Use the local loopback address.","details":None,"request_id":request.state.request_id},403)
        # Browser writes must originate from this same local origin. No open CORS.
        origins=request.headers.getlist("origin")
        origin=origins[0] if len(origins)==1 else None
        if request.method not in {"GET","HEAD","OPTIONS"} and (len(origins)>1 or (origin is not None and origin!=str(request.base_url).rstrip("/"))):
            return JSONResponse({"code":"ORIGIN_REJECTED","message":"Cross-origin mutations are disabled.","details":None,"request_id":request.state.request_id},403)
        try:content_length=int(request.headers.get("content-length","0"))
        except ValueError:return JSONResponse({"code":"MALFORMED_REQUEST","message":"Invalid Content-Length header.","details":None,"request_id":request.state.request_id},400)
        if content_length>MAX_COMPRESSED+MAX_JSON+1024*1024:
            return JSONResponse({"code":"SIZE_LIMIT","message":"Request exceeds upload limit.","details":None,"request_id":request.state.request_id},413)
        response=await call_next(request)
        response.headers["X-Request-ID"]=request.state.request_id
        response.headers["X-Content-Type-Options"]="nosniff"
        return response

    @app.exception_handler(ContractError)
    async def contract_error(request,e):
        code=404 if e.code=="NOT_FOUND" else 409 if e.code in {"FROZEN_REVISION","REVISION_CONFLICT","IDEMPOTENCY_CONFLICT"} else 413 if e.code=="SIZE_LIMIT" else 400 if e.code in {"INVALID_JSON","INVALID_ARCHIVE"} else 422
        return JSONResponse({"code":e.code,"message":str(e),"details":e.details,"request_id":request.state.request_id},code)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request,e):
        return JSONResponse({"code":"MALFORMED_REQUEST","message":"Request does not match the API schema.","details":str(e),"request_id":request.state.request_id},400)

    @app.exception_handler(HTTPException)
    async def http_error(request,e):
        return JSONResponse({"code":"NOT_FOUND" if e.status_code==404 else "HTTP_ERROR","message":str(e.detail),"details":None,"request_id":request.state.request_id},e.status_code)

    @app.get("/api/v1/health")
    def health():return {"status":"ok","schema_version":1,"storage":"sqlite","mode":"local_api"}

    @app.get("/api/v1/state")
    def state():
        suites=store.list("suite");datasets=store.list("dataset");configs=store.list("configuration");preds=store.list("prediction");jobs=store.jobs()
        suite=suites[0] if suites else None
        active_jobs=[j for j in jobs if suite and j["payload"]["suite_id"]==suite["id"]]
        last=active_jobs[0] if active_jobs else None
        ds=store.get(suite["dataset_id"]) if suite else (datasets[0] if datasets else None)
        matched={slot:next((p for p in preds if suite and p["suite_hash"]==suite.get("suite_hash") and store.get(p["configuration_id"])["name"].startswith(slot.upper()+" ·")),None) for slot in ("a","b")}
        return {"dataset":ds,"suite":suite,"configurations":{slot:store.get(p["configuration_id"]) if p else None for slot,p in matched.items()},"predictions":{slot:p["predictions"] if p else None for slot,p in matched.items()},"prediction_ids":{slot:p["id"] if p else None for slot,p in matched.items()},"comparison":last["result"] if last and last["status"]=="succeeded" else None,"jobs":active_jobs,"mode":"local_api"}

    @app.post("/api/v1/datasets")
    async def datasets(archive:UploadFile=File(...),annotations:UploadFile=File(...),class_scope:str=Form(...),annotation_complete:bool=Form(...),name:str=Form("Imported dataset")):
        raw=await archive.read(MAX_COMPRESSED+1);labels=await annotations.read(MAX_JSON+1)
        try:classes=json.loads(class_scope)
        except Exception:raise ContractError("CLASS_SCOPE","class_scope must be a JSON array of names.")
        return import_dataset(store,raw,labels,classes,annotation_complete,name)

    @app.post("/api/v1/demo")
    def demo():
        ds=fixture_dataset(store);suite=create_suite(store,ds["id"],[ds["images"][0]["id"]],"Workbench regression · 001")
        return {"dataset":ds,"suite":suite}

    @app.post("/api/v1/configurations")
    def configurations(body:dict):return configuration(store,body)

    @app.post("/api/v1/prediction-imports")
    def predictions(body:dict):return import_predictions(store,body)

    @app.post("/api/v1/suites")
    def suites(body:dict):return create_suite(store,body.get("dataset_id"),body.get("root_ids",[]),body.get("name","Regression suite"))

    @app.patch("/api/v1/variants/{identifier}")
    def review(identifier:str,body:dict):return review_variant(store,identifier,body.get("approval"),body.get("reason",""),body.get("expected_revision"))

    @app.post("/api/v1/suites/{identifier}/freeze")
    def freeze(identifier:str,body:dict):return freeze_suite(store,identifier,body.get("expected_revision"))

    @app.post("/api/v1/demo-predictions")
    def demo_predictions(body:dict):
        suite=store.get(body.get("suite_id"),"suite")
        if suite["origin"]!="synthetic_fixture":raise ContractError("FIXTURE_ONLY","Synthetic predictions are only available for synthetic fixture data.")
        result={}
        for slot in ("a","b"):
            config=configuration(store,{"name":slot.upper()+" · fixture "+("baseline" if slot=="a" else "candidate"),"adapter":"imported","weights_hash":"synthetic-contract-fixture-"+slot,"score_threshold":body.get("score_threshold",.5),"iou_threshold":body.get("iou_threshold",.5)})
            pred=import_predictions(store,{"schema_version":1,"suite_id":suite["id"],"configuration_id":config["id"],"predictions":fixture_predictions([i for i in suite["images"] if i["review"]=="approved"],slot)})
            result[slot]={"configuration":config,"prediction":pred}
        return result

    @app.post("/api/v1/comparisons")
    def comparisons(body:dict,idempotency_key:str|None=Header(default=None)):
        if not idempotency_key:raise ContractError("IDEMPOTENCY_REQUIRED","Supply an Idempotency-Key for comparison jobs.")
        return enqueue_comparison(store,body,idempotency_key)

    @app.get("/api/v1/jobs/{identifier}")
    def job(identifier:str):return store.job(identifier)

    @app.post("/api/v1/jobs/{identifier}/cancel")
    def cancel(identifier:str):
        return store.request_cancel(identifier)

    @app.get("/api/v1/comparisons/{identifier}/export")
    def export(identifier:str):return Response(export_bundle(store,identifier),media_type="application/zip",headers={"Content-Disposition":"attachment; filename=failureloop-evidence.zip"})

    @app.get("/api/v1/images/{filename}")
    def image(filename:str):
        if not re.fullmatch(r"[a-f0-9]{64}\.png",filename):raise ContractError("NOT_FOUND","Unknown image.")
        p=store.root/"images"/filename
        if not p.is_file():raise ContractError("NOT_FOUND","Unknown image.")
        return FileResponse(p,media_type="image/png")

    dist=Path(__file__).parents[3]/"dist"
    if dist.is_dir():app.mount("/",StaticFiles(directory=dist,html=True),name="web")
    return app

app=create_app()
