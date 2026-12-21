// Optional local QA runner compatibility. Never loaded by the app or build.
import {registerHooks} from 'node:module';
import {pathToFileURL} from 'node:url';
const modulePath=process.env.QA_PLAYWRIGHT_TEST_MODULE;
if(modulePath)registerHooks({resolve(specifier,context,next){return next(specifier==='@playwright/test'?pathToFileURL(modulePath).href:specifier,context);}});
