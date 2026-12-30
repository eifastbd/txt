
import os
import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE_URL = "https://www.jagobd.com"

CATEGORIES = [
    "https://www.jagobd.com/category/bangla-channel",
    "https://www.jagobd.com/category/islamic",
]

PLAYLIST_FILE = "try.m3u"
GROUP_TITLE = "👑JAGOBD👑"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
}


def get_html(url):
    try:
        response = requests.get(
            url, headers=HEADERS, timeout=25
        )
        response.raise_for_status()
        return response.text
    except requests.RequestException as error:
        print(f"Request error: {url} - {error}")
        return ""


def find_channels():
    channels = {}

    for category in CATEGORIES:
        html = get_html(category)
        if not html:
            continue

        soup = BeautifulSoup(html, "html.parser")

        for a in soup.select("a[href]"):
            link = urljoin(BASE_URL, a["href"])

            if "jagobd.com" not in link:
                continue

            if "/category/" in link:
                continue

            name = a.get_text(" ", strip=True)

            if name and link.startswith(BASE_URL):
                channels[link] = {
                    "name": name,
                    "page_url": link
                }

    return list(channels.values())


def find_logo(soup):
    for img in soup.select("img"):
        logo = (
            img.get("src")
            or img.get("data-src")
            or img.get("data-lazy-src")
            or img.get("data-original")
        )

        if logo:
            return urljoin(BASE_URL, logo)

    return ""


def find_stream(html):
    html = html.replace("\\/", "/")

    patterns = [
        r'https?://[^\s"\'<>]+?\.m3u8(?:\?[^\s"\'<>]*)?',
        r'https?://[^\s"\'<>]+?\.mpd(?:\?[^\s"\'<>]*)?'
    ]

    for pattern in patterns:
        match = re.search(pattern, html, re.I)

        if match:
            return match.group(0).rstrip(");,")

    return ""


def process_channel(channel):
    html = get_html(channel["page_url"])

    if not html:
        return None

    soup = BeautifulSoup(html, "html.parser")

    name = channel["name"]
    logo = find_logo(soup)

    stream = find_stream(html)

    if not stream:
        iframe = soup.find("iframe", src=True)

        if iframe:
            iframe_url = urljoin(
                channel["page_url"],
                iframe["src"]
            )

            iframe_html = get_html(iframe_url)

            if iframe_html:
                stream = find_stream(iframe_html)

    if not stream:
        print("Stream not found:", name)
        return None

    print("Found:", name)

    return {
        "name": name,
        "logo": logo,
        "url": stream
    }


def clean(value):
    return str(value).replace('"', "'").replace("\n", " ").strip()


def main():
    print("Searching JagoBD channels...")

    channels = find_channels()
    print("Total channels:", len(channels))

    results = []

    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = [
            executor.submit(process_channel, channel)
            for channel in channels
        ]

        for future in as_completed(futures):
            try:
                result = future.result()

                if result:
                    results.append(result)

            except Exception as error:
                print("Error:", error)

    if not results:
        print("No streams found. Existing playlist preserved.")
        return

    results.sort(key=lambda item: item["name"].lower())

    with open(PLAYLIST_FILE, "w", encoding="utf-8") as file:
        file.write("#EXTM3U\n")

        for channel in results:
            name = clean(channel["name"])
            logo = clean(channel["logo"])
            stream = channel["url"]

            file.write(
                f'#EXTINF:-1 tvg-name="{name}" '
                f'tvg-logo="{logo}" '
                f'group-title="{GROUP_TITLE}",{name}\n'
            )

            file.write(stream + "\n")

    print("Playlist updated successfully!")
    print("Total updated channels:", len(results))


if __name__ == "__main__":
    main()
