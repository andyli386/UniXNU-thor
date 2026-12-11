import AVFoundation
import AppKit
import ImageIO
let file = URL(fileURLWithPath: CommandLine.arguments[1])
let asset = AVURLAsset(url: file)
let generator = AVAssetImageGenerator(asset: asset)
generator.appliesPreferredTrackTransform = true
generator.maximumSize = CGSize(width:280,height:160)
let sheet = CGContext(data:nil,width:1120,height:280,bitsPerComponent:8,bytesPerRow:0,space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGImageAlphaInfo.noneSkipLast.rawValue)!
sheet.setFillColor(NSColor.black.cgColor)
sheet.fill(CGRect(x:0,y:0,width:1120,height:280))
for (i,t) in [0.5,3,6,9,12,15,18,21].enumerated() {
  let image = try generator.copyCGImage(at:CMTime(seconds:t,preferredTimescale:600),actualTime:nil)
  sheet.draw(image,in:CGRect(x:(i%4)*280,y:i<4 ? 140 : 0,width:280,height:138))
}
let jpg = NSBitmapImageRep(cgImage:sheet.makeImage()!).representation(using:.jpeg,properties:[.compressionFactor:0.75])!
try jpg.write(to:URL(fileURLWithPath:"video-contact.jpg"))
