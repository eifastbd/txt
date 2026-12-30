
import os
import re
import requests
from urllib.parse import urljoin, urlparse, parse_qs
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE_URL = "https://www.jagobd.com"
PLAYLIST_FILE = "try.m3u"

GROUP_TITLE = "👑JAGOBD👑"

CATEGORIES = [
    "https://www.jagobd.com/category/bangla-channel",
    "https://www.jagobd.com/category/islamic",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
}

session = requests.Session()
session.headers.update(HEADERS)


def get_html(url):
    try:
        response = session.get(url, timeout=25)
        response.raise_for_status()
        return response.text
    except requests.RequestException as error:
        print(f"[ERROR] {url}: {error}")
        return ""


def read_old_playlist():
    channels = {}

    if not os.path.exists(PLAYLIST_FILE):
        print("[INFO] Old playlist not found.")
        return channels

    with open(PLAYLIST_FILE, "r", encoding="utf-8") as file:
        lines = file.readlines()

    current = None

    for line in lines:
        line = line.strip()

        if line.startswith("#EXTINF:"):
            match = re.search(r",(.+)$", line)
            name = match.group(1).strip() if match else "Unknown"

            logo_match = re.search(
                r'tvg-logo="([^"]*)"', line
            )

            logo = logo_match.group(1) if logo_match else ""

            current = {
                "name": name,
                "logo": logo,
                "url": ""
            }

        elif line and not line.startswith("#") and current:
            current["url"] = line
            channels[current["name"].lower()] = current
            current = None

    return channels


def find_channel_pages():
    pages = {}

    for category in CATEGORIES:
        html = get_html(category)

        if not html:
            continue

        soup = BeautifulSoup(html, "html.parser")

        for a in soup.select("a[href]"):
            link = urljoin(BASE_URL, a["href"])
            name = a.get_text(" ", strip=True)

            if not name or not link.startswith(BASE_URL):
                continue

            if "/category/" in link:
                continue

            pages[link] = {
                "name": name,
                "page_url": link
            }

    return list(pages.values())


def extract_streams(html):
    html = html.replace("\\/", "/")

    pattern = (
        r'https?://static\.jagobd\.com\.bd/'
        r'[^\s"\'<>]+?\.m3u8'
        r'(?:\?[^\s"\'<>]*)?'
    )

    return list(dict.fromkeys(
        url.rstrip(");,")
        for url in re.findall(pattern, html, re.I)
    ))


def process_channel(channel):
    html = get_html(channel["page_url"])

    if not html:
        return None

    soup = BeautifulSoup(html, "html.parser")

    streams = extract_streams(html)

    if not streams:
        iframe = soup.find("iframe", src=True)

        if iframe:
            iframe_url = urljoin(
                channel["page_url"],
                iframe["src"]
            )

            iframe_html = get_html(iframe_url)

            if iframe_html:
                streams = extract_streams(iframe_html)

    if not streams:
        print("[NOT FOUND]", channel["name"])
        return None

    return {
        "name": channel["name"],
        "logo": "",
        "url": streams[0]
    }


def main():
    print("Reading old playlist...")

    old_channels = read_old_playlist()

    print("Old channels:", len(old_channels))

    print("Searching JagoBD...")

    pages = find_channel_pages()

    print("Found channel pages:", len(pages))

    updated = {}

    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = [
            executor.submit(process_channel, channel)
            for channel in pages
        ]

        for future in as_completed(futures):
            try:
                result = future.result()

                if not result:
                    continue

                key = result["name"].lower()

                if key in old_channels:
                    old = old_channels[key]

                    result["name"] = old["name"]
                    result["logo"] = old["logo"]

                updated[key] = result

            except Exception as error:
                print("[ERROR]", error)

    # Keep old channels when no new stream was found.
    for key, old in old_channels.items():
        if key not in updated:
            updated[key] = old
            print("[KEEP OLD]", old["name"])

    if not updated:
        print("[ERROR] No channels available. Playlist unchanged.")
        return

    temp_file = PLAYLIST_FILE + ".tmp"

    with open(temp_file, "w", encoding="utf-8") as file:
        file.write("#EXTM3U\n")

        for channel in sorted(
            updated.values(),
            key=lambda x: x["name"].lower()
        ):
            name = channel["name"].replace('"', "'")
            logo = channel["logo"].replace('"', "%22")
            stream = channel["url"]

            file.write(
                f'#EXTINF:-1 tvg-name="{name}" '
                f'tvg-logo="{logo}" '
                f'group-title="{GROUP_TITLE}",{name}\n'
            )

            file.write(stream + "\n")

    os.replace(temp_file, PLAYLIST_FILE)

    print("--------------------------------")
    print("Playlist update completed!")
    print("Total channels:", len(updated))
    print("Group Title:", GROUP_TITLE)
    print("Output:", PLAYLIST_FILE)
    print("--------------------------------")


if __name__ == "__main__":
    main()
