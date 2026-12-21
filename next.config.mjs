import {execSync} from 'node:child_process';
let commit='development';try{commit=execSync('git rev-parse HEAD',{encoding:'utf8'}).trim()}catch{}
export default {output:'export',images:{unoptimized:true},env:{NEXT_PUBLIC_BUILD_COMMIT:commit},experimental:{cpus:1,webpackMemoryOptimizations:true}};
