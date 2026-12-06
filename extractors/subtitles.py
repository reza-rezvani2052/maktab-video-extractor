"""Utilities for locating subtitle tracks on rendered Maktabkhooneh lesson pages."""


def extract_subtitle_urls(page) -> list[str]:
    """Return unique WebVTT URLs exposed by the lesson player or loaded by the page.

    Maktabkhooneh serves captions through signed download URLs. The URL is
    therefore read from the rendered page instead of being inferred from the
    video URL.
    """
    return page.evaluate(
        """
        () => {
            const urls = [];

            const addUrl = (rawUrl, element = null) => {
                if (!rawUrl) return;

                const kind = (element?.getAttribute("kind") || "").toLowerCase();
                if (
                    element?.tagName === "TRACK" &&
                    kind &&
                    !["subtitles", "captions"].includes(kind)
                ) {
                    return;
                }

                const type = (element?.getAttribute("type") || "").toLowerCase();
                let parsedUrl;
                try {
                    parsedUrl = new URL(rawUrl, document.baseURI);
                } catch {
                    return;
                }

                const fileParameter = parsedUrl.searchParams.get("file") || "";
                const isVtt =
                    parsedUrl.pathname.toLowerCase().endsWith(".vtt") ||
                    fileParameter.toLowerCase().endsWith(".vtt") ||
                    type === "text/vtt";

                if (isVtt) urls.push(parsedUrl.href);
            };

            document.querySelectorAll(
                "video track[src], video track[data-src], " +
                "track[src], track[data-src], source[src], source[data-src], a[href]"
            ).forEach(element => {
                const rawUrl =
                    element.getAttribute("src") ||
                    element.getAttribute("data-src") ||
                    element.getAttribute("href");
                addUrl(rawUrl, element);
            });

            // Some players fetch captions directly without leaving a track
            // element in the DOM. Resource timing entries can expose that URL.
            performance.getEntriesByType("resource").forEach(entry => {
                addUrl(entry.name);
            });

            return [...new Set(urls)];
        }
        """
    )
