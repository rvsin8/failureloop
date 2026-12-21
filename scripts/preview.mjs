import {productionServer} from './phase-server.mjs';
const port=Number(process.env.PORT??4173);
if(!Number.isInteger(port)||port<1||port>65535)throw new Error('PORT must be from1 to65535.');
const server=await productionServer('dist',port);
console.log(`FAILURELOOP production preview: ${server.url}`);
for(const signal of ['SIGINT','SIGTERM'])process.once(signal,async()=>{await server.close();process.exit(0);});
