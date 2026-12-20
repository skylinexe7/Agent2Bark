import Foundation
import CoreGraphics
import CoreText

// Use an 18pt page: NSImage's intrinsic size comes from the PDF MediaBox.
// A 44pt page made MenuBarExtra render the mark at 44pt and clip it to the
// menu-bar height, which is why the SwiftUI .frame had no effect.
let pageSize = CGSize(width: 18, height: 18)
let designSize: CGFloat = 1024
// Leave padding inside the 18pt page so the A + bubble match the visual size
// of the other menu-bar icons. A is Helvetica Neue Light instead of the app
// icon's Arial Rounded Bold. The menu bar mark uses Medium for more weight.
let contentFraction: CGFloat = 0.88

let output = URL(fileURLWithPath: "app/icon/MenuBarIcon.pdf")
var mediaBox = CGRect(origin: .zero, size: pageSize)
guard let context = CGContext(output as CFURL, mediaBox: &mediaBox, nil) else {
    fputs("cannot create PDF context\n", stderr)
    exit(1)
}

// A lighter weight than the app icon's Arial Rounded Bold: Helvetica Neue Light.
let font = CTFontCreateWithName("HelveticaNeue-Bold" as CFString, 760, nil)
let postScriptName = CTFontCopyPostScriptName(font) as String
print("font:", postScriptName)

var characters: [UniChar] = Array("A".utf16)
var glyphs = [CGGlyph](repeating: 0, count: characters.count)
CTFontGetGlyphsForCharacters(font, &characters, &glyphs, characters.count)

let glyphPath = CGMutablePath()
if let path = CTFontCreatePathForGlyph(font, glyphs[0], nil) {
    glyphPath.addPath(path)
}
let aBounds = glyphPath.boundingBoxOfPath
let aCenter = CGPoint(x: 500, y: designSize - 486)
var transform = CGAffineTransform(
    translationX: aCenter.x - aBounds.midX,
    y: aCenter.y - aBounds.midY
)
let centeredA = glyphPath.copy(using: &transform)!

// Solid message bubble: body + tail.
let body = CGPath(
    roundedRect: CGRect(x: 560, y: designSize - 800, width: 290, height: 210),
    cornerWidth: 96,
    cornerHeight: 96,
    transform: nil
)
let tail = CGMutablePath()
tail.move(to: CGPoint(x: 612, y: designSize - 782))
tail.addLine(to: CGPoint(x: 586, y: designSize - 886))
tail.addLine(to: CGPoint(x: 708, y: designSize - 800))
tail.closeSubpath()

// Center the union of A + bubble and fit it into the page with padding.
let union = CGMutablePath()
union.addPath(centeredA)
union.addPath(body)
union.addPath(tail)
let bounds = union.boundingBoxOfPath
let available = pageSize.width * contentFraction
let fitScale = min(available / bounds.width, available / bounds.height)
let tx = (pageSize.width - bounds.width * fitScale) / 2 - bounds.minX * fitScale
let ty = (pageSize.height - bounds.height * fitScale) / 2 - bounds.minY * fitScale

context.beginPDFPage(nil)
context.translateBy(x: tx, y: ty)
context.scaleBy(x: fitScale, y: fitScale)
context.setFillColor(CGColor(gray: 0, alpha: 1))
context.addPath(centeredA)
context.fillPath()
context.addPath(body)
context.fillPath()
context.addPath(tail)
context.fillPath()
context.endPDFPage()
context.closePDF()
print("wrote:", output.path)
