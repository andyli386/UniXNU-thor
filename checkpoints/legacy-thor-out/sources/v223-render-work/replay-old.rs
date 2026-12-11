#![allow(dead_code,private_interfaces)]
use std::sync::{Arc,Mutex,Condvar};
use std::thread;

#[derive(Clone,Copy)] struct ResourceOptions(bool);
#[derive(Clone,Copy,Debug)] struct Error;
enum AddressPlacement {Any}
enum IdPlacement {Outside,Program}
impl PartialEq for IdPlacement {fn eq(&self, o:&Self)->bool { std::mem::discriminant(self)==std::mem::discriminant(o)}}
impl Clone for IdPlacement {fn clone(&self)->Self{*self}}
impl Copy for IdPlacement {}
enum IdUse {Program(IdPlacement)}
struct Texture;
struct TextureDescriptor {placement:IdPlacement, usage:u32, texture_type:u32, valid:bool}
struct Pool<'a>(&'a Device);struct Address(u64);
impl<'a> Pool<'a>{fn device(&self)->&Device{self.0} fn gpu_address(&self)->Address{Address(8)}}
enum Problem{ForeignObject,LengthMismatch}
fn invalid(_:&str,_:Problem)->Error{Error}
struct Buffer;impl Buffer{fn keep_range_token(&self,token:bool)->Result<(),Error>{if token{Ok(())}else{Err(Error)}}}
struct HostBytes<'a>(&'a [u8]);impl<'a> HostBytes<'a>{fn from_slice(x:&'a[u8])->Self{Self(x)} fn len(&self)->usize{self.0.len()}}
struct HostRelease;impl HostRelease{fn new(_:(),_:())->Self{Self}}
enum Place {At(AddressPlacement),InPool{pool:u64,offset:u64,placement:AddressPlacement}}
enum BufferContents<'a>{Zero,Copy(&'a[u8]),CopyHost(HostBytes<'a>),NoCopy{memory:(),deallocator:(),keep_alive:()}}
struct BufferDescriptor<'a>{length:u64,resource_options:ResourceOptions,contents:BufferContents<'a>,placement:AddressPlacement,range_token:Option<bool>,range_of:Option<&'a Buffer>,pool_slot:Option<(Pool<'a>,u64)>}
#[derive(Default)]
struct State{asks:usize,observed:Vec<bool>,placed:bool,fails:bool,acked:usize,stop:bool}
struct Device(Arc<(Mutex<State>,Condvar)>);
impl Device{
 fn same(&self, o:&Self)->bool{std::ptr::eq(self,o)}
 fn keep_room(&self){let (lock,cv)=&*self.0;let mut s=lock.lock().unwrap();s.asks+=1;cv.notify_all();while s.acked<s.asks{s=cv.wait(s).unwrap();}}
 fn placement(&self)->Result<(),Error>{let mut s=self.0.0.lock().unwrap();if s.fails{return Err(Error)} s.placed=true;Ok(())}
 fn visible(&self,b:Buffer)->Buffer{b}
 fn own_memory_options(&self,_:&str,x:ResourceOptions)->Result<ResourceOptions,Error>{if x.0{Ok(x)}else{Err(Error)}}
 fn no_copy_options(&self,_:&str,x:ResourceOptions)->(ResourceOptions,bool){(x,false)}
 fn buffer_of_length(&self,_:&str,len:u64,_:ResourceOptions,_:AddressPlacement)->Result<(Buffer,()),Error>{if len==0{return Err(Error)}self.placement()?;Ok((Buffer,()))}
 fn buffer_with_bytes<T>(&self,_:&str,v:HostBytes,_:ResourceOptions,_:T)->Result<Buffer,Error>{if v.len()==0{return Err(Error)}self.placement()?;Ok(Buffer)}
 fn buffer_over_host_memory(&self,_:&str,_:(),len:u64,_:ResourceOptions,_:HostRelease,_:Place,_:bool,_:bool)->Result<Buffer,Error>{if len==0{return Err(Error)}self.placement()?;Ok(Buffer)}
 fn zero_buffer(&self,_:&str,len:u64,_:ResourceOptions,_:Place)->Result<Buffer,Error>{if len==0{return Err(Error)}self.placement()?;Ok(Buffer)}
 fn shared_place(&self,_:&str,_:&Buffer,_:&BufferContents<'_>,_:u64,placement:AddressPlacement,_:bool)->Result<Place,Error>{Ok(Place::At(placement))}
 fn degrade_system_memory<F:FnOnce()->String>(&self,_:&Buffer,_:(),_:F){}
 fn texture_options<'a>(&self,_:&str,x:&'a TextureDescriptor)->Result<&'a TextureDescriptor,Error>{if x.valid{Ok(x)}else{Err(Error)}}
 fn check_texture_placement(&self,_:&str,_:IdPlacement,_:u32,_:u32)->Result<(),Error>{Ok(())}
 fn texture_as(&self,_:&str,_:&TextureDescriptor,_:IdUse)->Result<Texture,Error>{self.placement()?;Ok(Texture)}
 fn take_device_sampler(&self){}
    pub fn new_texture(&self, descriptor: &TextureDescriptor) -> Result<Texture, Error> {
        const CALL: &str = "new_texture";
        self.keep_room();
        let descriptor = &self.texture_options(CALL, descriptor)?;
        // An `Outside` texture takes no ID, so no ID's limit applies.
        if descriptor.placement != IdPlacement::Outside {
            self.check_texture_placement(
                CALL,
                descriptor.placement,
                descriptor.usage,
                descriptor.texture_type,
            )?;
        }
        let texture = self.texture_as(CALL, descriptor, IdUse::Program(descriptor.placement))?;
        self.take_device_sampler();
        Ok(texture)
    }
    pub fn new_buffer(&self, length: u64, options: ResourceOptions) -> Result<Buffer, Error> {
        self.keep_room();
        let options = self.own_memory_options("new_buffer", options)?;
        let (buffer, class) =
            self.buffer_of_length("new_buffer", length, options, AddressPlacement::Any)?;
        self.degrade_system_memory(&buffer, class, || {
            format!("a `Shared` buffer of {length} bytes")
        });
        Ok(self.visible(buffer))
    }
    pub fn new_buffer_with_bytes(
        &self,
        bytes: &[u8],
        options: ResourceOptions,
    ) -> Result<Buffer, Error> {
        const CALL: &str = "new_buffer_with_bytes";
        self.keep_room();
        let options = self.own_memory_options(CALL, options)?;
        let bytes = HostBytes::from_slice(bytes);
        let buffer = self.buffer_with_bytes(CALL, bytes, options, AddressPlacement::Any)?;
        Ok(self.visible(buffer))
    }
    pub fn new_buffer_with_descriptor(
        &self,
        descriptor: BufferDescriptor<'_>,
    ) -> Result<Buffer, Error> {
        const CALL: &str = "new_buffer_with_descriptor";
        self.keep_room();
        let BufferDescriptor {
            length,
            resource_options,
            contents,
            placement,
            range_token,
            range_of,
            pool_slot,
        } = descriptor;
        let place = match (range_of, pool_slot) {
            (Some(other), slot) => {
                let in_pool = slot.is_some();
                self.shared_place(CALL, other, &contents, length, placement, in_pool)?
            }
            (None, Some((pool, offset))) => {
                if !pool.device().same(self) {
                    return Err(invalid(CALL, Problem::ForeignObject));
                }
                Place::InPool {
                    pool: pool.gpu_address().0,
                    offset,
                    placement,
                }
            }
            (None, None) => Place::At(placement),
        };
        let (resource_options, drops_writes) = match contents {
            BufferContents::NoCopy { .. } => self.no_copy_options(CALL, resource_options),
            _ => (self.own_memory_options(CALL, resource_options)?, false),
        };
        let buffer = match contents {
            BufferContents::Zero => self.zero_buffer(CALL, length, resource_options, place),
            BufferContents::Copy(bytes) => {
                if bytes.len() as u64 != length {
                    return Err(invalid(CALL, Problem::LengthMismatch));
                }
                let bytes = HostBytes::from_slice(bytes);
                self.buffer_with_bytes(CALL, bytes, resource_options, place)
            }
            BufferContents::CopyHost(bytes) => {
                if bytes.len() as u64 != length {
                    return Err(invalid(CALL, Problem::LengthMismatch));
                }
                self.buffer_with_bytes(CALL, bytes, resource_options, place)
            }
            // SAFETY: the `HostMemory` constructor's caller vouched for `length` bytes at the
            // pointer.
            BufferContents::NoCopy {
                memory,
                deallocator,
                keep_alive,
            } => unsafe {
                self.buffer_over_host_memory(
                    CALL,
                    memory,
                    length,
                    resource_options,
                    HostRelease::new(deallocator, keep_alive),
                    place,
                    false,
                    drops_writes,
                )
            },
        }?;
        if let Some(token) = range_token {
            buffer.keep_range_token(token)?;
        }
        Ok(self.visible(buffer))
    }
}
fn main(){
 let old=std::env::args().nth(1).unwrap()=="old";
 let shared=Arc::new((Mutex::new(State::default()),Condvar::new()));
 let other=shared.clone();
 let worker=thread::spawn(move||{let (lock,cv)=&*other;let mut s=lock.lock().unwrap();loop{while s.acked==s.asks&&!s.stop{s=cv.wait(s).unwrap()}if s.stop{break}let was_placed=s.placed;s.observed.push(was_placed);s.acked+=1;cv.notify_all()}});
 let d=Device(shared.clone());let mut tests=0;
 for slot in 0..7 {for case in 0..3{ for _ in 0..8{
  let (lock,cv)=&*shared;{let mut s=lock.lock().unwrap();s.asks=0;s.acked=0;s.observed.clear();s.placed=false;s.fails=case==2;}
  let len=if case==1{0}else{4};let bytes=if case==1{&[][..]}else{&[0,1,2,3][..]};
  let ok=match slot {
   0=>d.new_texture(&TextureDescriptor{placement:IdPlacement::Program,usage:1,texture_type:1,valid:case!=1}).is_ok(),
   1=>d.new_buffer(len,ResourceOptions(true)).is_ok(),
   2=>d.new_buffer_with_bytes(bytes,ResourceOptions(true)).is_ok(),
   _=>{ let contents=match slot {3=>BufferContents::Zero,4=>BufferContents::Copy(bytes),5=>BufferContents::CopyHost(HostBytes(bytes)),_=>BufferContents::NoCopy{memory:(),deallocator:(),keep_alive:()}};
      d.new_buffer_with_descriptor(BufferDescriptor{length:len,resource_options:ResourceOptions(true),contents,placement:AddressPlacement::Any,range_token:Some(true),range_of:None,pool_slot:None}).is_ok()}
  };
  assert_eq!(ok,case==0);let s=lock.lock().unwrap();
  assert_eq!(s.asks,usize::from(old||ok));assert_eq!(s.observed,if old {vec![false]}else if ok{vec![true]}else{vec![]});
  assert_eq!(s.placed,ok);drop(s);tests+=1;
 }}}
 {let mut s=shared.0.lock().unwrap();s.stop=true;shared.1.notify_all();}
 worker.join().unwrap();println!("PASS {tests} actual-entry cases old={old} with concurrent keeper, 7 success/invalid/OOM paths");
}
