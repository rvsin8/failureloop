"use client";
import {useEffect} from 'react';
import {DiagnosticsDownload} from '../apps/web/DiagnosticPanel';
import {recordDiagnostic} from '../apps/web/diagnostics';
export default function ErrorPage({error,reset}:{error:Error;reset:()=>void}){useEffect(()=>{recordDiagnostic('boundary',error);},[error]);return <main className="panel" style={{padding:28,maxWidth:640,margin:'24px auto'}}><h1>The workspace could not open.</h1><p>Your saved browser evidence has not been removed. Try opening it again.</p><p>Diagnostics contain only error class, time and counts.</p><div className="bottom-actions"><button className="button primary" onClick={reset}>Try again</button><DiagnosticsDownload/></div></main>}
