import {spawn} from 'node:child_process';
const args=process.argv.slice(2);const read=(name,fallback)=>{const i=args.indexOf(name);return i>=0?args[i+1]:fallback};
const child=spawn(process.execPath,['node_modules/next/dist/bin/next','dev','--webpack','--hostname',read('--host','127.0.0.1'),'--port',read('--port',process.env.PORT||'3000')],{stdio:'inherit'});
for(const signal of ['SIGINT','SIGTERM'])process.on(signal,()=>child.kill(signal));
child.on('exit',code=>process.exit(code??1));
