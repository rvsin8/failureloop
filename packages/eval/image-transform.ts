/** A separable Gaussian for browsers without Canvas2D.filter.
 * Uses a normalized three-sigma kernel and clamped edge pixels. Retained PNGs,
 * not a claim of byte-identical renderer output, remain the evidence authority.
 */
export function gaussianBlurRGBA(pixels:Uint8ClampedArray,width:number,height:number,sigma:number):Uint8ClampedArray{
 if(!Number.isInteger(width)||!Number.isInteger(height)||width<1||height<1||pixels.length!==width*height*4||!Number.isFinite(sigma)||sigma<0||sigma>8)throw new RangeError('Invalid blur geometry or radius.');
 if(sigma===0)return pixels.slice();
 const radius=Math.ceil(3*sigma),kernel=Array.from({length:radius*2+1},(_,i)=>Math.exp(-((i-radius)**2)/(2*sigma*sigma))),sum=kernel.reduce((a,b)=>a+b,0);
 for(let i=0;i<kernel.length;i++)kernel[i]/=sum;
 const horizontal=new Float32Array(pixels.length),output=new Uint8ClampedArray(pixels.length);
 for(let y=0;y<height;y++)for(let x=0;x<width;x++)for(let channel=0;channel<4;channel++){
  let value=0;for(let d=-radius;d<=radius;d++)value+=pixels[(y*width+Math.max(0,Math.min(width-1,x+d)))*4+channel]*kernel[d+radius];
  horizontal[(y*width+x)*4+channel]=value;
 }
 for(let y=0;y<height;y++)for(let x=0;x<width;x++)for(let channel=0;channel<4;channel++){
  let value=0;for(let d=-radius;d<=radius;d++)value+=horizontal[(Math.max(0,Math.min(height-1,y+d))*width+x)*4+channel]*kernel[d+radius];
  output[(y*width+x)*4+channel]=value;
 }
 return output;
}
