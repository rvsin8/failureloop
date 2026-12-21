import{renderVariation,type VariationJob}from'./render-variation';
self.postMessage({type:'ready',supported:typeof OffscreenCanvas!=='undefined'&&typeof createImageBitmap==='function'});
self.onmessage=async(event:MessageEvent<VariationJob>)=>{
 try{const blob=await renderVariation(event.data,new OffscreenCanvas(event.data.width,event.data.height));self.postMessage({type:'complete',blob});}
 catch{self.postMessage({type:'error'});}
};
