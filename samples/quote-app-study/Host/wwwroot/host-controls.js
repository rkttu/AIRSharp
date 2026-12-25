(() => {
    const style = document.createElement("style");
    style.textContent = "#quoteHostStop{position:fixed;right:1rem;bottom:1rem;z-index:20;padding:.6rem 1rem;border:1px solid #334155;border-radius:.4rem;background:#fff;color:#172033;font:inherit}#quoteHostStop:focus-visible{outline:3px solid #1d4ed8}@media print{#quoteHostStop{display:none!important}}";
    document.head.append(style);
    const button = document.createElement("button");
    button.id = "quoteHostStop";
    button.type = "button";
    button.textContent = "앱 종료";
    button.addEventListener("click", async () => {
        button.disabled = true;
        try {
            const response = await fetch("/api/stop", { method: "POST", headers: { "X-Quote-Host": "request-stop" } });
            if (!response.ok) throw new Error("Unable to stop the host");
            button.textContent = "앱을 종료했습니다";
        } catch {
            button.disabled = false;
            button.textContent = "종료를 다시 시도합니다";
        }
    });
    document.body.append(button);
})();
