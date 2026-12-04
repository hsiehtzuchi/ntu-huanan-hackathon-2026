// 用 macOS 內建 WebKit（Safari 同一個引擎）截圖，模擬 Safari 縮放。
// 用法：wkshot <網址> <CSS寬> <CSS高> <縮放> <輸出.png> [等幾秒，預設 1.5]
// 視窗大小＝CSS 寬高 × 縮放，pageZoom＝縮放，跟 Safari 的 ⌘－ 一樣；視窗放在螢幕外，不搶焦點。
// 印出 innerWidth、scrollWidth（大於 innerWidth 就是橫向超出）和 console 錯誤。
import AppKit
import WebKit

let a = CommandLine.arguments
guard a.count >= 6, let url = URL(string: a[1]), let w = Double(a[2]), let h = Double(a[3]), let z = Double(a[4]) else {
    FileHandle.standardError.write("用法：wkshot <網址> <CSS寬> <CSS高> <縮放> <輸出.png> [等幾秒]\n".data(using: .utf8)!); exit(2)
}
let out = a[5]; let zoomArg = CGFloat(z)
let wait = a.count > 6 ? (Double(a[6]) ?? 1.5) : 1.5

final class Shot: NSObject, WKNavigationDelegate, WKScriptMessageHandler {
    let web: WKWebView
    let win: NSWindow
    var errs: [String] = []
    init(_ size: NSSize) {
        let cfg = WKWebViewConfiguration()
        let ucc = WKUserContentController()
        ucc.addUserScript(WKUserScript(source: "addEventListener('error',e=>webkit.messageHandlers.err.postMessage(String(e.message)));" +
            "const _ce=console.error;console.error=(...x)=>{webkit.messageHandlers.err.postMessage(x.join(' '));_ce(...x)};",
            injectionTime: .atDocumentStart, forMainFrameOnly: true))
        cfg.userContentController = ucc
        web = WKWebView(frame: NSRect(origin: .zero, size: size), configuration: cfg)
        win = NSWindow(contentRect: NSRect(x: -20000, y: -20000, width: size.width, height: size.height),
                       styleMask: [.borderless], backing: .buffered, defer: false)
        super.init()
        ucc.add(self, name: "err")
        web.pageZoom = zoomArg
        web.navigationDelegate = self
        // 螢幕外的視窗 WebKit 會當成看不到：動畫停在 0、requestAnimationFrame 不跑。關掉遮蔽偵測（同學習系統 snap.swift 10/15 的做法）
        let occ = Selector(("_setWindowOcclusionDetectionEnabled:"))
        if web.responds(to: occ) {
            typealias SetBool = @convention(c) (AnyObject, Selector, Bool) -> Void
            unsafeBitCast(web.method(for: occ), to: SetBool.self)(web, occ, false)
        }
        win.contentView = web
        win.orderFrontRegardless()
    }
    func userContentController(_ u: WKUserContentController, didReceive m: WKScriptMessage) { errs.append("\(m.body)") }
    func webView(_ v: WKWebView, didFail n: WKNavigation!, withError e: Error) { print("載入失敗：\(e.localizedDescription)"); exit(1) }
    func webView(_ v: WKWebView, didFailProvisionalNavigation n: WKNavigation!, withError e: Error) { print("載入失敗：\(e.localizedDescription)"); exit(1) }
    func webView(_ v: WKWebView, didFinish n: WKNavigation!) {
        DispatchQueue.main.asyncAfter(deadline: .now() + wait) {
            // 第 7 個參數是 1：多印超出畫面右邊的元素（最深的幾個）
            let probe = a.count > 7 ? "+'\\n'+[...document.querySelectorAll('body *')].filter(e=>e.getBoundingClientRect().right>innerWidth+1&&![...e.children].some(c=>c.getBoundingClientRect().right>innerWidth+1)).slice(0,6).map(e=>e.tagName+'.'+e.className+' right='+Math.round(e.getBoundingClientRect().right)+' w='+Math.round(e.getBoundingClientRect().width)+' '+(e.textContent||'').trim().slice(0,30)).join('\\n')" : ""
            let anim = "+' 動畫='+document.getAnimations().slice(0,3).map(x=>x.playState+'@'+Math.round(x.currentTime||0)).join(';')+' h1透明度='+(document.querySelector('h1')?getComputedStyle(document.querySelector('h1')).opacity:'-')+' 文件可見='+document.visibilityState"
            v.evaluateJavaScript("[innerWidth, document.documentElement.scrollWidth, innerHeight].join(',')" + anim + probe) { r, _ in
                let conf = WKSnapshotConfiguration()
                v.takeSnapshot(with: conf) { img, err in
                    guard let img = img, let tiff = img.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff),
                          let png = rep.representation(using: .png, properties: [:]) else { print("截圖失敗：\(String(describing: err))"); exit(1) }
                    try? png.write(to: URL(fileURLWithPath: out))
                    let parts = "\(r ?? "")".split(separator: ",")
                    let over = parts.count >= 2 && (Int(parts[1]) ?? 0) > (Int(parts[0]) ?? 0)
                    print("innerWidth,scrollWidth,innerHeight=\(r ?? "?") \(over ? "橫向超出" : "沒超出") 錯誤=\(self.errs.count) \(self.errs.prefix(3).joined(separator: " | "))")
                    exit(0)
                }
            }
        }
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.prohibited)
let shot = Shot(NSSize(width: w * z, height: h * z))
shot.web.load(URLRequest(url: url))
DispatchQueue.main.asyncAfter(deadline: .now() + 60) { print("逾時"); exit(1) }
app.run()
