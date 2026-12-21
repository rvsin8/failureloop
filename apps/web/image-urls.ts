import type{EvidenceImage}from'../../packages/eval/engine';
type Source=Pick<EvidenceImage,'hash'|'dataUrl'>;
const entries=new Map<string,{dataUrl:string;url:string;bytes:number}>();let bytes=0;const limit=32*1024*1024;
/** Rendering URLs are ephemeral. Authoritative persisted/exported PNG strings never change. */
export function rememberImageBlob(image:Source,blob:Blob){
 if(typeof window==='undefined'||entries.has(image.hash)||bytes+blob.size>limit)return;
 try{entries.set(image.hash,{dataUrl:image.dataUrl,url:URL.createObjectURL(blob),bytes:blob.size});bytes+=blob.size;}catch{/* Optional rendering cache: the authoritative data URL remains usable. */}
}
export function imageUrl(image:EvidenceImage):string{
 const cached=entries.get(image.hash);return cached&&cached.dataUrl===image.dataUrl?cached.url:image.dataUrl||(image as EvidenceImage&{url?:string}).url||'';
}
export function retainImageUrls(hashes:Set<string>){for(const[hash,entry]of entries)if(!hashes.has(hash)){URL.revokeObjectURL(entry.url);bytes-=entry.bytes;entries.delete(hash);}}
