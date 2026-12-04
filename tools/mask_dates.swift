// 用 macOS Vision 讀字，找出年份（19xx、20xx），蓋同樣的灰塊，原地覆寫 PNG。
//   swift mask_dates.swift [--find] 圖1.png 圖2.png ...
// --find：只印每張找到幾個年份和位置（JSON 一行一張），不改圖。
import AppKit
import Foundation
import Vision

let gray = CGColor(red: 0.5, green: 0.5, blue: 0.5, alpha: 1)
let year = try! NSRegularExpression(pattern: "(?<![0-9])(19|20)[0-9]{2}(?![0-9])")

func load(_ path: String) -> CGImage? {
    guard let img = NSImage(contentsOfFile: path) else { return nil }
    var r = CGRect(origin: .zero, size: img.size)
    return img.cgImage(forProposedRect: &r, context: nil, hints: nil)
}

func yearBoxes(_ cg: CGImage) throws -> [CGRect] {
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    req.recognitionLanguages = ["zh-Hant", "en-US"]
    try VNImageRequestHandler(cgImage: cg).perform([req])
    var out: [CGRect] = []
    let w = CGFloat(cg.width), h = CGFloat(cg.height)
    for obs in req.results ?? [] {
        guard let cand = obs.topCandidates(1).first else { continue }
        let s = cand.string
        for m in year.matches(in: s, range: NSRange(s.startIndex..., in: s)) {
            guard let r = Range(m.range, in: s), let box = try? cand.boundingBox(for: r) else { continue }
            let b = box.boundingBox  // 0 到 1，原點在左下
            out.append(CGRect(x: b.minX * w, y: b.minY * h, width: b.width * w, height: b.height * h))
        }
    }
    return out
}

func paint(_ cg: CGImage, _ boxes: [CGRect], to path: String) -> Bool {
    let cs = CGColorSpace(name: CGColorSpace.sRGB)!
    guard let ctx = CGContext(data: nil, width: cg.width, height: cg.height, bitsPerComponent: 8,
                              bytesPerRow: 0, space: cs, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
    else { return false }
    ctx.draw(cg, in: CGRect(x: 0, y: 0, width: cg.width, height: cg.height))
    ctx.setFillColor(gray)
    let pad = CGFloat(cg.height) * 0.004
    for b in boxes { ctx.fill(b.insetBy(dx: -pad, dy: -pad)) }
    guard let outImg = ctx.makeImage(),
          let dest = CGImageDestinationCreateWithURL(URL(fileURLWithPath: path) as CFURL, "public.png" as CFString, 1, nil)
    else { return false }
    CGImageDestinationAddImage(dest, outImg, nil)
    return CGImageDestinationFinalize(dest)
}

var args = Array(CommandLine.arguments.dropFirst())
let findOnly = args.first == "--find"
if findOnly { args.removeFirst() }
var failed = false
for path in args {
    guard let cg = load(path), let boxes = try? yearBoxes(cg) else {
        FileHandle.standardError.write("讀不了 \(path)\n".data(using: .utf8)!)
        failed = true
        continue
    }
    if findOnly {
        let list = boxes.map { "[\(Int($0.minX)),\(Int($0.minY)),\(Int($0.width)),\(Int($0.height))]" }
        print("{\"file\": \"\(path)\", \"boxes\": [\(list.joined(separator: ","))]}")
    } else if !boxes.isEmpty && !paint(cg, boxes, to: path) {
        FileHandle.standardError.write("寫不了 \(path)\n".data(using: .utf8)!)
        failed = true
    }
}
exit(failed ? 1 : 0)
