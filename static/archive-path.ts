const rawArchive='https://raw.githubusercontent.com/cashall-supernova/echo-jwst/main/';
export function archiveFileUrl(file:string,base:string){
 if(/^data\/[a-f0-9]{64}\.bin$/.test(file))return base+file;
 if(/^archive-data\/[a-f0-9]{64}\.bin$/.test(file))return rawArchive+file;
 throw Error('Invalid archive file path.');
}
