import '../apps/web/style.css';
import '../apps/web/phase.css';
import {DiagnosticListener} from '../apps/web/DiagnosticPanel';
import localFont from 'next/font/local';
const recursive=localFont({src:'./fonts/Recursive-Text.woff2',variable:'--font-recursive',weight:'300 1000',display:'swap',fallback:['Arial']});
const display=localFont({src:'./fonts/Recursive-Display.woff2',variable:'--font-recursive-display',weight:'300 1000',display:'swap',preload:false,fallback:['Arial']});
const mono=localFont({src:'./fonts/Recursive-Mono.woff2',variable:'--font-recursive-mono',weight:'300 1000',display:'swap',preload:false,fallback:['monospace']});
const companionProbe="if(['localhost','127.0.0.1','[::1]'].includes(location.hostname)&&navigator.onLine!==false){globalThis.failureloopCompanionHealth=fetch('/api/v1/health',{signal:AbortSignal.timeout(750)}).then(r=>r.ok?r.json():null).catch(()=>null);}";
import type {Metadata,Viewport} from 'next';
export const metadata:Metadata={title:'FAILURELOOP · Vision Regression Lab',description:'Inspect, review, freeze, compare, and independently replay detector regression evidence.'};
export const viewport:Viewport={width:'device-width',initialScale:1,viewportFit:'cover'};
export default function Layout({children}:{children:React.ReactNode}){return <html lang="en" className={`${recursive.variable} ${display.variable} ${mono.variable}`} suppressHydrationWarning><head><script dangerouslySetInnerHTML={{__html:companionProbe}}/><link rel="preload" as="fetch" crossOrigin="anonymous" href="/photo-example.jpg"/></head><body><DiagnosticListener/>{children}</body></html>}
