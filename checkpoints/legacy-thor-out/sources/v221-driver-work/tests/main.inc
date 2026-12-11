int main(){
 const std::pair<OSType,unsigned> changed[]={{kCVPixelFormatType_8IndexedGray_WhiteIsZero,1},{kCVPixelFormatType_16BE555,2},{kCVPixelFormatType_16LE5551,2},{kCVPixelFormatType_16Gray,2},{kCVPixelFormatType_TwoComponent8,2},{kCVPixelFormatType_OneComponent10,2},{kCVPixelFormatType_OneComponent12,2},{kCVPixelFormatType_24RGB,3},{kCVPixelFormatType_24BGR,3},{kCVPixelFormatType_48RGB,6},{kCVPixelFormatType_TwoComponent32Float,8},{kCVPixelFormatType_64ARGB,8},{kCVPixelFormatType_64RGBALE,8}};
 const std::pair<OSType,unsigned> controls[]={{kCVPixelFormatType_32BGRA,4},{kCVPixelFormatType_32RGBA,4},{kCVPixelFormatType_OneComponent8,1},{kCVPixelFormatType_OneComponent16Half,2},{kCVPixelFormatType_TwoComponent16Half,4},{kCVPixelFormatType_64RGBAHalf,8},{kCVPixelFormatType_128RGBAFloat,16},{FOURCC('?','?','?','?'),4}};
 unsigned checks=0,registered=0,nativePixelBuffers=0;
 for(auto [fmt,bpe]:changed){
  unsigned slot=candidate::kPackedFormatCount;assert(candidate::defaultBytesPerElement(fmt,&slot)==bpe && slot<candidate::kPackedFormatCount);
  assert(candidate::reservePackedReport(slot) && candidate::reservePackedReport(slot) && !candidate::reservePackedReport(slot));
  assert(base::defaultBytesPerElement(fmt)==4 && candidate::defaultBytesPerElement(fmt)==bpe);checks++;
  auto desc=CVPixelFormatDescriptionCreateWithPixelFormatType(nullptr,fmt);
  if(desc){
    auto bits=(CFNumberRef)CFDictionaryGetValue(desc,kCVPixelFormatBitsPerBlock);
    auto wide=(CFNumberRef)CFDictionaryGetValue(desc,kCVPixelFormatBlockWidth);int nb=0,nw=1;
    if(bits)assert(CFNumberGetValue(bits,kCFNumberIntType,&nb));
    if(wide)assert(CFNumberGetValue(wide,kCFNumberIntType,&nw));
    if(bits && nw>0){assert(nb==8*int(bpe)*nw);++registered;}CFRelease(desc);
  }
  for(auto width:{1u,65u,257u,1440u})for(auto height:{1u,5u,3200u})for(unsigned offset:{0u,128u,4096u}){
    Surface ss{};Props props{};auto s=candidate::layout(&ss,&props,fmt,0,width,height,offset);assert(s && s->planes[0].bytesPerElement==bpe && s->planes[0].bytesPerRow==alignUp(uint64_t(width)*bpe,MINISURF_ROW_ALIGN) && s->alloc==uint64_t(s->planes[0].bytesPerRow)*height+offset);++checks;
    props.row=width*bpe;props.alloc=props.row*height+offset;assert(candidate::layout(&ss,&props,fmt,0,width,height,offset) && ss.alloc==props.alloc && ss.planes[0].bytesPerRow==props.row);++checks;
    if(props.row>1){props.row--;assert(!candidate::layout(&ss,&props,fmt,0,width,height,offset));++checks;}
    props.row=width*4;props.alloc=props.row*height+offset;Surface old{};assert(candidate::layout(&ss,&props,fmt,4,width,height,offset) && base::layout(&old,&props,fmt,4,width,height,offset) && !memcmp(&ss,&old,sizeof(ss)));++checks;
  }
  CFDictionaryRef empty=CFDictionaryCreate(nullptr,nullptr,nullptr,0,&kCFTypeDictionaryKeyCallBacks,&kCFTypeDictionaryValueCallBacks);
  const void *key=kCVPixelBufferIOSurfacePropertiesKey,*value=empty;
  auto attrs=CFDictionaryCreate(nullptr,&key,&value,1,&kCFTypeDictionaryKeyCallBacks,&kCFTypeDictionaryValueCallBacks);
  CVPixelBufferRef pb=nullptr;auto err=CVPixelBufferCreate(nullptr,257,5,fmt,attrs,&pb);
  if(!err && pb){auto surface=CVPixelBufferGetIOSurface(pb);if(surface){assert(IOSurfaceGetBytesPerElement(surface)==bpe);++nativePixelBuffers;}CVPixelBufferRelease(pb);}
  CFRelease(attrs);CFRelease(empty);
 }
 for(auto [fmt,bpe]:controls){unsigned slot=candidate::kPackedFormatCount;assert(candidate::defaultBytesPerElement(fmt,&slot)==bpe && slot==candidate::kPackedFormatCount && !candidate::reservePackedReport(slot));assert(base::defaultBytesPerElement(fmt)==bpe && candidate::defaultBytesPerElement(fmt)==bpe);++checks;}
 assert(registered>=6);assert(nativePixelBuffers>=5);
 printf("13 wrong packed-format defaults reproduced, %u geometry/control assertions, %u CoreVideo format registration agreements, %u native CVPixelBuffer-backed IOSurface element-size agreements.\n",checks,registered,nativePixelBuffers);
}
