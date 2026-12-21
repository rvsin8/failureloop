import{createWorkspaceStore}from'./browser-store';
const store=createWorkspaceStore();
self.postMessage({type:'ready',supported:typeof indexedDB!=='undefined'});
self.onmessage=async event=>{try{await store.save(event.data.value,event.data.frozen,event.data.checkpoint);self.postMessage({type:'saved'});}catch{self.postMessage({type:'error'});}};
