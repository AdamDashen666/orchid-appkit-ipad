import AppKit
import ImageIO

let folder=URL(fileURLWithPath:CommandLine.arguments[1],isDirectory:true)
for (name,pixels) in [("Orchid76@2x",152),("Orchid83.5@2x",167),("Orchid76",76),("Orchid40@2x",80)] {
    let space=CGColorSpaceCreateDeviceRGB()
    let c=CGContext(data:nil,width:pixels,height:pixels,bitsPerComponent:8,bytesPerRow:0,space:space,bitmapInfo:CGImageAlphaInfo.noneSkipLast.rawValue)!
    c.scaleBy(x:CGFloat(pixels)/100,y:CGFloat(pixels)/100)
    let colors=[CGColor(srgbRed:0.53,green:0.37,blue:0.99,alpha:1),CGColor(srgbRed:0.27,green:0.17,blue:0.69,alpha:1)]
    c.drawLinearGradient(CGGradient(colorsSpace:space, colors:colors as CFArray,locations:[0,1])!,start:CGPoint(x:12,y:100),end:CGPoint(x:78,y:0),options:[.drawsBeforeStartLocation,.drawsAfterEndLocation])
    c.setStrokeColor(CGColor(gray:1,alpha:1))
    c.setLineWidth(7); c.setLineCap(.round); c.setLineJoin(.round)
    for points in [[CGPoint(x:32,y:65),CGPoint(x:16,y:50),CGPoint(x:32,y:35)],[CGPoint(x:68,y:65),CGPoint(x:84,y:50),CGPoint(x:68,y:35)]] {
        c.addLines(between:points); c.strokePath()
    }
    c.setStrokeColor(CGColor(srgbRed:0.62,green:1,blue:0.86,alpha:1))
    c.addLines(between:[CGPoint(x:57,y:76),CGPoint(x:43,y:24)]); c.strokePath()
    let url=folder.appendingPathComponent(name+".png")
    let dest=CGImageDestinationCreateWithURL(url as CFURL,"public.png" as CFString,1,nil)!
    CGImageDestinationAddImage(dest,c.makeImage()!,nil)
    precondition(CGImageDestinationFinalize(dest))
}
