import {gaussianBlurRGBA} from '../../packages/eval/image-transform';
export type VariationJob={blob:Blob;width:number;height:number;parameters:{factor?:number;radius?:number;quality?:number}};
async function encode(canvas:HTMLCanvasElement|OffscreenCanvas,type='image/png',quality?:number):Promise<Blob>{
 if('convertToBlob' in canvas)return canvas.convertToBlob({type,quality});
 return new Promise((resolve,reject)=>canvas.toBlob(value=>value?resolve(value):reject(new Error('Image encoding failed.')),type,quality));
}
/** Same pixel operations on a worker canvas or the compatibility main-thread canvas. */
export async function renderVariation(job:VariationJob,canvas:HTMLCanvasElement|OffscreenCanvas):Promise<Blob>{
 const {width,height,parameters:p}=job;if(!Number.isInteger(width)||!Number.isInteger(height)||width<1||height<1||width*height>12_000_000)throw new Error('Invalid image geometry.');
 canvas.width=width;canvas.height=height;const ctx=canvas.getContext('2d') as CanvasRenderingContext2D|OffscreenCanvasRenderingContext2D|null;if(!ctx)throw new Error('Image rendering is unavailable.');
 const bitmap=await createImageBitmap(job.blob);try{
  if(bitmap.width!==width||bitmap.height!==height)throw new Error('Image dimensions do not match.');
  if(p.factor!==undefined){ctx.drawImage(bitmap,0,0);const pixels=ctx.getImageData(0,0,width,height);for(let j=0;j<pixels.data.length;j+=4)for(let k=0;k<3;k++)pixels.data[j+k]=Math.min(255,Math.round(pixels.data[j+k]*p.factor));ctx.putImageData(pixels,0,0);}
  else{const native=typeof Reflect.get(ctx,'filter')==='string';if(p.radius!==undefined&&native)ctx.filter=`blur(${p.radius}px)`;ctx.drawImage(bitmap,0,0);if(p.radius!==undefined&&!native){const pixels=ctx.getImageData(0,0,width,height);pixels.data.set(gaussianBlurRGBA(pixels.data,width,height,p.radius));ctx.putImageData(pixels,0,0);}}
 }finally{bitmap.close();}
 let blob=await encode(canvas,p.quality!==undefined?'image/jpeg':'image/png',p.quality!==undefined?p.quality/100:undefined);
 if(p.quality!==undefined){const decoded=await createImageBitmap(blob);try{ctx.filter='none';ctx.drawImage(decoded,0,0);}finally{decoded.close();}blob=await encode(canvas);}
 return blob;
}
