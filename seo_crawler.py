#!/usr/bin/env python3
"""
Nosy CMO — Screaming Frog-Style SEO Crawler
Crawls kodemsecurity.com and produces a structured audit JSON.
"""

import json
import time
import re
import sys
from datetime import datetime
from urllib.parse import urljoin, urlparse, urlunparse
from collections import defaultdict

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError:
    print("ERROR: Missing dependencies. Run: pip3 install requests beautifulsoup4")
    sys.exit(1)

TARGET_DOMAIN = "kodemsecurity.com"
START_URL = "https://www.kodemsecurity.com"
MAX_PAGES = 80
CRAWL_DELAY = 0.5  # seconds between requests
REQUEST_TIMEOUT = 15

HEADERS = {
    "User-Agent": "NosyCMO-SEOBot/1.0 (internal audit; contact mahesh.babu@kodemsecurity.com)",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}

# SEO thresholds
TITLE_MIN = 30
TITLE_MAX = 60
META_DESC_MIN = 70
META_DESC_MAX = 160
URL_MAX_LENGTH = 115
H1_MAX_LENGTH = 70


def normalize_url(url):
    """Normalize URL: lowercase scheme/host, remove fragments, trailing slashes on non-root."""
    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    normalized = urlunparse((scheme, netloc, path, parsed.params, parsed.query, ""))
    return normalized


def is_internal(url):
    """Check if URL belongs to the target domain."""
    parsed = urlparse(url)
    return TARGET_DOMAIN in parsed.netloc


def is_crawlable(url):
    """Skip non-HTML resources."""
    skip_extensions = {
        ".pdf", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp",
        ".mp4", ".mp3", ".zip", ".gz", ".tar", ".css", ".js",
        ".ico", ".woff", ".woff2", ".ttf", ".eot", ".xml",
    }
    path = urlparse(url).path.lower()
    return not any(path.endswith(ext) for ext in skip_extensions)


def fetch_page(session, url):
    """Fetch a page and return (response, elapsed_ms) or (None, 0) on error."""
    try:
        start = time.time()
        resp = session.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT, allow_redirects=True)
        elapsed_ms = int((time.time() - start) * 1000)
        return resp, elapsed_ms
    except requests.exceptions.TooManyRedirects:
        return None, 0
    except requests.exceptions.ConnectionError:
        return None, 0
    except requests.exceptions.Timeout:
        return None, 0
    except Exception:
        return None, 0


def extract_page_data(url, resp, elapsed_ms, depth):
    """Extract all SEO-relevant data from a page response."""
    final_url = normalize_url(resp.url)
    status_code = resp.status_code
    content_type = resp.headers.get("content-type", "")

    data = {
        "url": url,
        "final_url": final_url,
        "status_code": status_code,
        "redirect_chain": [normalize_url(r.url) for r in resp.history] if resp.history else [],
        "depth": depth,
        "response_time_ms": elapsed_ms,
        "content_type": content_type,
        "title": None,
        "title_length": 0,
        "meta_description": None,
        "meta_description_length": 0,
        "meta_robots": None,
        "canonical_url": None,
        "h1_tags": [],
        "h2_tags": [],
        "h3_tags": [],
        "images_total": 0,
        "images_missing_alt": 0,
        "internal_links": [],
        "external_links": [],
        "has_schema_markup": False,
        "schema_types": [],
        "og_title": None,
        "og_description": None,
        "og_image": None,
        "twitter_card": None,
        "word_count": 0,
        "issues": [],
        "warnings": [],
    }

    if status_code >= 400:
        data["issues"].append(f"HTTP {status_code} error")
        return data, []

    if "text/html" not in content_type:
        return data, []

    try:
        soup = BeautifulSoup(resp.text, "html.parser")
    except Exception:
        data["issues"].append("Failed to parse HTML")
        return data, []

    # --- Title ---
    title_tag = soup.find("title")
    if title_tag:
        title_text = title_tag.get_text().strip()
        data["title"] = title_text
        data["title_length"] = len(title_text)
        if data["title_length"] < TITLE_MIN:
            data["warnings"].append(f"Title too short ({data['title_length']} chars, min {TITLE_MIN})")
        elif data["title_length"] > TITLE_MAX:
            data["warnings"].append(f"Title too long ({data['title_length']} chars, max {TITLE_MAX})")
    else:
        data["issues"].append("Missing title tag")

    # --- Meta Description ---
    meta_desc = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    if meta_desc and meta_desc.get("content"):
        desc_text = meta_desc["content"].strip()
        data["meta_description"] = desc_text
        data["meta_description_length"] = len(desc_text)
        if data["meta_description_length"] < META_DESC_MIN:
            data["warnings"].append(f"Meta desc too short ({data['meta_description_length']} chars, min {META_DESC_MIN})")
        elif data["meta_description_length"] > META_DESC_MAX:
            data["warnings"].append(f"Meta desc too long ({data['meta_description_length']} chars, max {META_DESC_MAX})")
    else:
        data["warnings"].append("Missing meta description")

    # --- Meta Robots ---
    meta_robots = soup.find("meta", attrs={"name": re.compile(r"^robots$", re.I)})
    if meta_robots:
        robots_content = meta_robots.get("content", "").lower()
        data["meta_robots"] = robots_content
        if "noindex" in robots_content:
            data["issues"].append("Page set to noindex — blocked from search engines")

    # --- Canonical ---
    canonical = soup.find("link", attrs={"rel": "canonical"})
    if canonical and canonical.get("href"):
        canon_url = normalize_url(canonical["href"])
        data["canonical_url"] = canon_url
        if canon_url != normalize_url(final_url):
            data["warnings"].append(f"Non-self canonical: {canon_url}")
    else:
        data["warnings"].append("Missing canonical tag")

    # --- H1 ---
    h1_tags = soup.find_all("h1")
    data["h1_tags"] = [h.get_text().strip() for h in h1_tags]
    if not h1_tags:
        data["issues"].append("Missing H1 tag")
    elif len(h1_tags) > 1:
        data["warnings"].append(f"Multiple H1 tags ({len(h1_tags)} found)")
    else:
        h1_text = data["h1_tags"][0]
        if len(h1_text) > H1_MAX_LENGTH:
            data["warnings"].append(f"H1 too long ({len(h1_text)} chars)")

    # --- H2, H3 ---
    data["h2_tags"] = [h.get_text().strip() for h in soup.find_all("h2")]
    data["h3_tags"] = [h.get_text().strip() for h in soup.find_all("h3")]

    # --- Images ---
    images = soup.find_all("img")
    data["images_total"] = len(images)
    missing_alt = [img for img in images if not img.get("alt") and not img.get("alt") == ""]
    data["images_missing_alt"] = len(missing_alt)
    if missing_alt:
        data["warnings"].append(f"{len(missing_alt)} image(s) missing alt text")

    # --- Links (internal discovery + external count) ---
    internal_links = []
    external_links = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith("#") or href.startswith("mailto:") or href.startswith("tel:"):
            continue
        abs_url = urljoin(final_url, href)
        abs_url_norm = normalize_url(abs_url)
        if is_internal(abs_url_norm):
            internal_links.append(abs_url_norm)
        else:
            external_links.append(abs_url_norm)

    data["internal_links"] = list(set(internal_links))
    data["external_links"] = list(set(external_links))

    # --- Schema Markup ---
    schema_scripts = soup.find_all("script", attrs={"type": "application/ld+json"})
    if schema_scripts:
        data["has_schema_markup"] = True
        for script in schema_scripts:
            try:
                schema_data = json.loads(script.string or "{}")
                schema_type = schema_data.get("@type", "Unknown")
                if isinstance(schema_type, list):
                    data["schema_types"].extend(schema_type)
                else:
                    data["schema_types"].append(schema_type)
            except Exception:
                pass
    else:
        data["warnings"].append("No structured data (schema.org/JSON-LD)")

    # --- Open Graph ---
    og_title = soup.find("meta", attrs={"property": "og:title"})
    og_desc = soup.find("meta", attrs={"property": "og:description"})
    og_image = soup.find("meta", attrs={"property": "og:image"})
    data["og_title"] = og_title["content"] if og_title and og_title.get("content") else None
    data["og_description"] = og_desc["content"] if og_desc and og_desc.get("content") else None
    data["og_image"] = og_image["content"] if og_image and og_image.get("content") else None
    if not data["og_title"]:
        data["warnings"].append("Missing og:title")
    if not data["og_image"]:
        data["warnings"].append("Missing og:image")

    # --- Twitter Card ---
    twitter_card = soup.find("meta", attrs={"name": re.compile(r"^twitter:card$", re.I)})
    data["twitter_card"] = twitter_card["content"] if twitter_card and twitter_card.get("content") else None
    if not data["twitter_card"]:
        data["warnings"].append("Missing twitter:card")

    # --- Word Count ---
    for element in soup(["script", "style", "nav", "footer", "header"]):
        element.decompose()
    text = soup.get_text(separator=" ")
    words = [w for w in text.split() if w.strip()]
    data["word_count"] = len(words)
    if data["word_count"] < 300:
        data["warnings"].append(f"Low word count ({data['word_count']} words)")

    # --- URL issues ---
    url_path = urlparse(url).path
    if len(url) > URL_MAX_LENGTH:
        data["warnings"].append(f"URL too long ({len(url)} chars)")
    if "_" in url_path:
        data["warnings"].append("URL contains underscores (use hyphens)")
    if any(c.isupper() for c in url_path):
        data["warnings"].append("URL contains uppercase characters")

    return data, internal_links


def check_robots_txt(session):
    """Fetch and parse robots.txt."""
    result = {"url": f"{START_URL}/robots.txt", "exists": False, "content": None,
              "sitemap_urls": [], "disallowed_paths": [], "issues": []}
    try:
        resp = session.get(f"{START_URL}/robots.txt", headers=HEADERS, timeout=10)
        if resp.status_code == 200:
            result["exists"] = True
            result["content"] = resp.text[:2000]
            for line in resp.text.splitlines():
                line = line.strip()
                if line.lower().startswith("sitemap:"):
                    result["sitemap_urls"].append(line.split(":", 1)[1].strip())
                elif line.lower().startswith("disallow:"):
                    path = line.split(":", 1)[1].strip()
                    if path:
                        result["disallowed_paths"].append(path)
        else:
            result["issues"].append(f"robots.txt returned HTTP {resp.status_code}")
    except Exception as e:
        result["issues"].append(f"Could not fetch robots.txt: {e}")
    return result


def check_sitemap(session, sitemap_urls):
    """Check if sitemap.xml exists and is valid."""
    result = {"exists": False, "url": None, "url_count": 0, "issues": []}
    candidates = sitemap_urls or [f"{START_URL}/sitemap.xml"]
    for candidate in candidates:
        try:
            resp = session.get(candidate, headers=HEADERS, timeout=10)
            if resp.status_code == 200:
                result["exists"] = True
                result["url"] = candidate
                # Count <loc> entries
                loc_count = resp.text.lower().count("<loc>")
                result["url_count"] = loc_count
                break
            else:
                result["issues"].append(f"Sitemap at {candidate} returned HTTP {resp.status_code}")
        except Exception as e:
            result["issues"].append(f"Could not fetch sitemap at {candidate}: {e}")
    if not result["exists"]:
        result["issues"].append("No sitemap found")
    return result


def analyze_duplicates(pages):
    """Find duplicate titles, meta descriptions."""
    title_map = defaultdict(list)
    desc_map = defaultdict(list)
    for p in pages:
        if p["title"]:
            title_map[p["title"].lower()].append(p["url"])
        if p["meta_description"]:
            desc_map[p["meta_description"].lower()].append(p["url"])
    duplicate_titles = {t: urls for t, urls in title_map.items() if len(urls) > 1}
    duplicate_descs = {d: urls for d, urls in desc_map.items() if len(urls) > 1}
    return duplicate_titles, duplicate_descs


def generate_summary(pages, robots, sitemap, duplicate_titles, duplicate_descs):
    """Generate a structured summary of all findings."""
    total = len(pages)
    status_dist = defaultdict(int)
    for p in pages:
        bucket = (p["status_code"] // 100) * 100
        status_dist[bucket] += 1

    issues_count = sum(len(p["issues"]) for p in pages)
    warnings_count = sum(len(p["warnings"]) for p in pages)

    missing_title = [p["url"] for p in pages if not p["title"]]
    missing_h1 = [p["url"] for p in pages if not p["h1_tags"] and p["status_code"] < 400]
    missing_meta_desc = [p["url"] for p in pages if not p["meta_description"] and p["status_code"] < 400]
    missing_canonical = [p["url"] for p in pages if not p["canonical_url"] and p["status_code"] < 400]
    noindex_pages = [p["url"] for p in pages if p["meta_robots"] and "noindex" in p["meta_robots"]]
    pages_4xx = [p["url"] for p in pages if 400 <= p["status_code"] < 500]
    pages_5xx = [p["url"] for p in pages if p["status_code"] >= 500]
    redirect_pages = [p["url"] for p in pages if p["redirect_chain"]]
    missing_schema = [p["url"] for p in pages if not p["has_schema_markup"] and p["status_code"] < 400]
    missing_og_image = [p["url"] for p in pages if not p["og_image"] and p["status_code"] < 400]
    low_word_count = [p["url"] for p in pages if p["word_count"] < 300 and p["status_code"] < 400]
    images_missing_alt = sum(p["images_missing_alt"] for p in pages)

    # SEO Health Score (0-10)
    score = 10.0
    deductions = []

    if not robots["exists"]:
        score -= 0.5
        deductions.append("robots.txt missing (-0.5)")
    if not sitemap["exists"]:
        score -= 0.5
        deductions.append("sitemap.xml missing (-0.5)")
    if missing_title:
        penalty = min(len(missing_title) * 0.5, 1.5)
        score -= penalty
        deductions.append(f"Missing titles: {len(missing_title)} pages (-{penalty})")
    if missing_h1:
        penalty = min(len(missing_h1) * 0.3, 1.0)
        score -= penalty
        deductions.append(f"Missing H1: {len(missing_h1)} pages (-{penalty})")
    if missing_meta_desc:
        penalty = min(len(missing_meta_desc) * 0.2, 0.8)
        score -= penalty
        deductions.append(f"Missing meta desc: {len(missing_meta_desc)} pages (-{penalty})")
    if duplicate_titles:
        penalty = min(len(duplicate_titles) * 0.3, 0.9)
        score -= penalty
        deductions.append(f"Duplicate titles: {len(duplicate_titles)} groups (-{penalty})")
    if duplicate_descs:
        penalty = min(len(duplicate_descs) * 0.2, 0.6)
        score -= penalty
        deductions.append(f"Duplicate meta descs: {len(duplicate_descs)} groups (-{penalty})")
    if pages_4xx:
        penalty = min(len(pages_4xx) * 0.3, 1.0)
        score -= penalty
        deductions.append(f"4xx errors: {len(pages_4xx)} pages (-{penalty})")
    if missing_schema:
        penalty = min(len(missing_schema) * 0.1, 0.5)
        score -= penalty
        deductions.append(f"No schema markup: {len(missing_schema)} pages (-{penalty})")
    if noindex_pages:
        deductions.append(f"noindex on {len(noindex_pages)} pages (review intent)")

    score = max(0.0, round(score, 1))

    avg_response_time = 0
    timed_pages = [p for p in pages if p["response_time_ms"] > 0]
    if timed_pages:
        avg_response_time = int(sum(p["response_time_ms"] for p in timed_pages) / len(timed_pages))

    return {
        "crawl_date": datetime.now().isoformat(),
        "target_domain": TARGET_DOMAIN,
        "start_url": START_URL,
        "total_pages_crawled": total,
        "seo_health_score": score,
        "score_deductions": deductions,
        "status_distribution": dict(status_dist),
        "avg_response_time_ms": avg_response_time,
        "critical_issues": {
            "missing_title_tags": missing_title,
            "missing_h1_tags": missing_h1,
            "pages_4xx": pages_4xx,
            "pages_5xx": pages_5xx,
            "noindex_pages": noindex_pages,
        },
        "high_priority_issues": {
            "missing_meta_descriptions": missing_meta_desc,
            "missing_canonical_tags": missing_canonical,
            "duplicate_titles": duplicate_titles,
            "duplicate_meta_descriptions": duplicate_descs,
            "pages_with_redirects": redirect_pages,
            "low_word_count_pages": low_word_count,
        },
        "medium_priority_issues": {
            "missing_schema_markup": missing_schema,
            "missing_og_image": missing_og_image,
            "images_missing_alt_text_total": images_missing_alt,
        },
        "robots_txt": robots,
        "sitemap": sitemap,
        "total_issues": issues_count,
        "total_warnings": warnings_count,
    }


def crawl():
    """Main crawl loop."""
    session = requests.Session()
    session.headers.update(HEADERS)

    visited = set()
    queue = [(normalize_url(START_URL), 0)]  # (url, depth)
    pages = []

    print(f"[SEO Crawler] Starting crawl of {START_URL}", flush=True)
    print(f"[SEO Crawler] Max pages: {MAX_PAGES}", flush=True)

    # Check robots.txt and sitemap first
    print("[SEO Crawler] Checking robots.txt...", flush=True)
    robots = check_robots_txt(session)
    print(f"[SEO Crawler] robots.txt: {'found' if robots['exists'] else 'NOT FOUND'}", flush=True)

    sitemap = check_sitemap(session, robots.get("sitemap_urls", []))
    print(f"[SEO Crawler] sitemap.xml: {'found' if sitemap['exists'] else 'NOT FOUND'} ({sitemap['url_count']} URLs)", flush=True)

    while queue and len(pages) < MAX_PAGES:
        url, depth = queue.pop(0)

        if url in visited:
            continue
        if not is_crawlable(url):
            continue
        if not is_internal(url):
            continue

        visited.add(url)

        print(f"[SEO Crawler] [{len(pages)+1}/{MAX_PAGES}] depth={depth} {url}", flush=True)

        resp, elapsed_ms = fetch_page(session, url)
        if resp is None:
            pages.append({
                "url": url, "final_url": url, "status_code": 0,
                "issues": ["Request failed / connection error"], "warnings": [],
                "depth": depth, "response_time_ms": 0,
            })
            time.sleep(CRAWL_DELAY)
            continue

        page_data, internal_links = extract_page_data(url, resp, elapsed_ms, depth)
        pages.append(page_data)

        # Queue new internal links
        for link in internal_links:
            if link not in visited and is_crawlable(link):
                queue.append((link, depth + 1))

        time.sleep(CRAWL_DELAY)

    print(f"[SEO Crawler] Crawl complete. {len(pages)} pages processed.", flush=True)

    # Analyze duplicates
    duplicate_titles, duplicate_descs = analyze_duplicates(pages)

    # Generate summary
    summary = generate_summary(pages, robots, sitemap, duplicate_titles, duplicate_descs)

    return {
        "summary": summary,
        "pages": pages,
    }


def main():
    import os
    from pathlib import Path

    output_dir = Path(__file__).parent / "seo"
    output_dir.mkdir(exist_ok=True)

    date_str = datetime.now().strftime("%Y-%m-%d")
    output_path = output_dir / f"seo-audit-{date_str}.json"

    result = crawl()

    with open(output_path, "w") as f:
        json.dump(result, f, indent=2)

    # Print key findings to stdout for logging
    s = result["summary"]
    print("\n" + "="*60, flush=True)
    print("SEO AUDIT SUMMARY", flush=True)
    print("="*60, flush=True)
    print(f"Pages crawled:     {s['total_pages_crawled']}", flush=True)
    print(f"SEO Health Score:  {s['seo_health_score']}/10", flush=True)
    print(f"4xx errors:        {len(s['critical_issues']['pages_4xx'])}", flush=True)
    print(f"Missing H1:        {len(s['critical_issues']['missing_h1_tags'])}", flush=True)
    print(f"Missing meta desc: {len(s['high_priority_issues']['missing_meta_descriptions'])}", flush=True)
    print(f"Duplicate titles:  {len(s['high_priority_issues']['duplicate_titles'])}", flush=True)
    print(f"No schema markup:  {len(s['medium_priority_issues']['missing_schema_markup'])}", flush=True)
    print(f"Avg response time: {s['avg_response_time_ms']}ms", flush=True)
    print(f"\nFull audit saved to: {output_path}", flush=True)

    # Print path for the calling script to pick up
    print(f"\nSEO_AUDIT_PATH={output_path}", flush=True)


if __name__ == "__main__":
    main()
