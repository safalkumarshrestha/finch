import SwiftUI
import WebKit

struct CommandView: View {
    @AppStorage("pendingPreview") private var pending = ""
    @State private var draft: String?
    var body: some View {
        VStack {
            if !pending.isEmpty {
                Text(pending).lineLimit(3)
                HStack {
                    Button("Load preview") { draft = pending; pending = "" }
                    Button("Discard") { pending = "" }
                }
            }
            AgentView(draft: $draft)
        }
    }
}
struct AgentView: UIViewRepresentable {
    @Binding var draft: String?
    final class Delegate: NSObject, WKNavigationDelegate, WKUIDelegate {
        var loaded = false
        var queued: String?
        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
            loaded = true
            preview(webView)
        }
        func preview(_ webView: WKWebView) {
            guard let text = queued, loaded else { return }
            queued = nil
            webView.callAsyncJavaScript("return window.finchDraft(text)", arguments: ["text": text], in: nil, in: .page, completionHandler: { _ in })
        }
        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            guard let url = action.request.url else { decisionHandler(.cancel); return }
            if url.isFileURL && url.lastPathComponent == "index.html" {
                decisionHandler(.allow)
                return
            }
            decisionHandler(.cancel)
            let allowed = ["mailto","shortcuts"].contains(url.scheme ?? "") ||
                (url.scheme == "https" && ["www.google.com","maps.apple.com"].contains(url.host ?? ""))
            if allowed && action.navigationType == .linkActivated {
                UIApplication.shared.open(url)
            }
        }
        func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                     initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
            guard var presenter = webView.window?.rootViewController else { completionHandler(false); return }
            while let next = presenter.presentedViewController { presenter = next }
            let alert = UIAlertController(title:"Finch",message:message,preferredStyle:.alert)
            alert.addAction(UIAlertAction(title:"Cancel",style:.cancel){ _ in completionHandler(false) })
            alert.addAction(UIAlertAction(title:"Continue",style:.default){ _ in completionHandler(true) })
            presenter.present(alert,animated:true)
        }
    }
    func makeCoordinator() -> Delegate { Delegate() }
    func makeUIView(context: Context) -> WKWebView {
        let settings = WKWebViewConfiguration()
        settings.applicationNameForUserAgent = "FinchEmbedded"
        let view = WKWebView(frame:.zero,configuration:settings)
        view.navigationDelegate=context.coordinator
        view.uiDelegate=context.coordinator
        if let index = Bundle.main.url(forResource:"index",withExtension:"html",subdirectory:"Portable") {
            view.loadFileURL(index,allowingReadAccessTo:index.deletingLastPathComponent())
        } else {
            view.loadHTMLString("<p>Missing Portable folder. Check target resources.</p>",baseURL:nil)
        }
        return view
    }
    func updateUIView(_ uiView: WKWebView, context: Context) {
        guard let text = draft else { return }
        context.coordinator.queued = text
        context.coordinator.preview(uiView)
        DispatchQueue.main.async { if draft == text { draft = nil } }
    }
}
