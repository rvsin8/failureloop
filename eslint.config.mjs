import nextVitals from 'eslint-config-next/core-web-vitals';
import nextTypes from 'eslint-config-next/typescript';
const compilerRules=Object.fromEntries(nextVitals.flatMap(config=>Object.keys(config.rules??{})).filter(name=>name.startsWith('react-hooks/')&&!['react-hooks/rules-of-hooks','react-hooks/exhaustive-deps'].includes(name)).map(name=>[name,'off']));
export default [...nextVitals,...nextTypes,{ignores:['node_modules/**','.next/**','out/**','dist/**','next-env.d.ts','**/*.py','**/*.json','**/*.md','docs/**']},{settings:{next:{rootDir:'.'}},rules:{...compilerRules,'@typescript-eslint/no-unused-vars':['error',{argsIgnorePattern:'^_',varsIgnorePattern:'^_'}]}},{files:['apps/web/main.tsx','apps/web/workspace.ts'],rules:{'@typescript-eslint/no-explicit-any':'warn'}}];
