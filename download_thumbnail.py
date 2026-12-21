import argparse
import os
import re
import sys
from pathlib import Path
import requests

SCRIPT_DIR = Path(__file__).resolve().parent
INDEX_HTML = SCRIPT_DIR / "index.html"
SAVE_DIR = SCRIPT_DIR / "thumbnail"
TIMEOUT_SECONDS = 15
THUMBNAIL_QUALITIES = ("maxresdefault.jpg", "sddefault.jpg", "hqdefault.jpg")


def get_api_key() -> str:
    """環境変数 YOUTUBE_API_KEY から API キーを取得する。"""
    api_key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not api_key:
        print(
            "❌ 環境変数 YOUTUBE_API_KEY が設定されていません。\n"
            "   例 (PowerShell): $env:YOUTUBE_API_KEY = \"YOUR_API_KEY\"\n"
            "   例 (bash):       export YOUTUBE_API_KEY=\"YOUR_API_KEY\"",
            file=sys.stderr,
        )
        sys.exit(1)
    return api_key


def extract_playlist_ids_from_index(index_path: Path) -> list[str]:
    """index.html からユニークな再生リストIDを抽出する（&si= 等のクエリは除去）。"""
    if not index_path.exists():
        print(f"❌ {index_path} が見つかりませんでした。", file=sys.stderr)
        return []

    html = index_path.read_text(encoding="utf-8")
    raw_ids = re.findall(r'id:\s*"([^"]+)"', html)
    unique_ids: list[str] = []
    seen: set[str] = set()
    for raw_id in raw_ids:
        clean_id = raw_id.split("&", 1)[0].strip()
        if clean_id and clean_id not in seen:
            seen.add(clean_id)
            unique_ids.append(clean_id)
    return unique_ids


def get_first_video_id(playlist_id: str, api_key: str) -> str | None:
    """指定したYouTube再生リストの最初の動画IDを取得する。"""
    url = "https://www.googleapis.com/youtube/v3/playlistItems"
    params = {
        "part": "snippet",
        "playlistId": playlist_id,
        "maxResults": 1,
        "key": api_key,
    }
    try:
        response = requests.get(url, params=params, timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
        data = response.json()
    except requests.RequestException as exc:
        print(f"⚠️ 再生リスト {playlist_id} のAPI取得に失敗しました: {exc}")
        return None
    except ValueError as exc:
        print(f"⚠️ 再生リスト {playlist_id} のレスポンス解析に失敗しました: {exc}")
        return None

    items = data.get("items", [])
    if not items:
        print(f"⚠️ 再生リスト {playlist_id} から動画を取得できませんでした。")
        return None

    try:
        return items[0]["snippet"]["resourceId"]["videoId"]
    except (KeyError, TypeError):
        print(f"⚠️ 再生リスト {playlist_id} の動画IDが見つかりませんでした。")
        return None


def download_thumbnail(video_id: str, playlist_id: str, save_dir: Path) -> bool:
    """高解像度から順にサムネイルを試行し、取得できたものを保存する。"""
    for quality in THUMBNAIL_QUALITIES:
        url = f"https://img.youtube.com/vi/{video_id}/{quality}"
        try:
            response = requests.get(url, timeout=TIMEOUT_SECONDS)
        except requests.RequestException as exc:
            print(f"⚠️ {playlist_id} ({quality}) の取得でエラー: {exc}")
            continue

        if response.status_code == 200 and response.content:
            filepath = save_dir / f"{playlist_id}.jpg"
            filepath.write_bytes(response.content)
            print(f"✅ {filepath.name} を保存しました ({quality})。")
            return True

    print(f"⚠️ {playlist_id}.jpg のサムネイル取得に失敗しました。")
    return False


def main() -> None:
    parser = argparse.ArgumentParser(
        description="YouTube再生リストのサムネイル画像をダウンロードします。"
    )
    parser.add_argument(
        "--ids",
        nargs="+",
        help="取得対象の再生リストID（省略時は index.html から欠落分を自動抽出）",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="既存のサムネイルがあっても index.html の全IDを再取得する",
    )
    args = parser.parse_args()

    api_key = get_api_key()
    SAVE_DIR.mkdir(parents=True, exist_ok=True)

    if args.ids:
        target_ids = [pid.split("&", 1)[0].strip() for pid in args.ids if pid.strip()]
    else:
        all_ids = extract_playlist_ids_from_index(INDEX_HTML)
        if args.all:
            target_ids = all_ids
        else:
            target_ids = [pid for pid in all_ids if not (SAVE_DIR / f"{pid}.jpg").exists()]

    if not target_ids:
        print("🎉 取得対象のサムネイルはありません（すべて取得済みです）。")
        return

    print(f"📋 取得対象: {len(target_ids)} 件")
    success_count = 0
    for playlist_id in target_ids:
        video_id = get_first_video_id(playlist_id, api_key)
        if video_id and download_thumbnail(video_id, playlist_id, SAVE_DIR):
            success_count += 1

    print(f"🎉 完了: {success_count}/{len(target_ids)} 件のサムネイルを保存しました。")


if __name__ == "__main__":
    main()
