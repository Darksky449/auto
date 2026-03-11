import os
import json
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
import phonenumbers
from phonenumbers.phonenumberutil import NumberParseException


# -----------------------
# Formatting + cache
# -----------------------

def format_number(number, default_country="PK"):
    """
    Format a phone number to E.164 format (e.g., +923123456789 or +447712345678).
    Prioritizes international if adding '+' makes it valid; falls back to PK assumptions.
    """
    number = str(number).replace(" ", "").strip()

    # If already starts with '+', return as is (assume international)
    if number.startswith("+"):
        return number

    # Step 1: Try adding '+' and parse as international (global, no default country)
    potential_intl = "+" + number
    try:
        parsed = phonenumbers.parse(potential_intl, None)
        if phonenumbers.is_valid_number(parsed):
            return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    except NumberParseException:
        pass

    # Step 2: Fallback to PK-specific formatting
    if len(number) == 10 and number.startswith('3'):  # e.g., 3123456789 → +923123456789
        pk_number = "+92" + number
    elif len(number) == 11 and number.startswith('03'):  # e.g., 03123456789 → +923123456789
        pk_number = "+92" + number[1:]
    elif len(number) == 12 and number.startswith('92'):  # e.g., 923123456789 → +923123456789
        pk_number = "+" + number
    else:
        pk_number = "+92" + number  # Last resort

    try:
        parsed = phonenumbers.parse(pk_number, "PK")
        if phonenumbers.is_valid_number(parsed):
            return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    except NumberParseException:
        pass

    # If all fails, return the international attempt (even if invalid, to avoid wrong prefix)
    return potential_intl


def load_cache(cache_file="eyecon_cache.json"):
    """Load cached Eyecon results from a JSON file."""
    try:
        if os.path.exists(cache_file):
            with open(cache_file, "r", encoding="utf-8") as f:
                return json.load(f)
        return {}
    except Exception:
        return {}


def save_cache(cache, cache_file="eyecon_cache.json"):
    """Save Eyecon results to a JSON cache file."""
    try:
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False)
    except Exception:
        pass


# -----------------------
# RapidAPI key helper
# -----------------------

def _get_rapidapi_key():
    """
    1) Streamlit secrets if available
    2) Environment variable fallback
    """
    try:
        import streamlit as st
        if hasattr(st, "secrets") and "RAPIDAPI_KEY" in st.secrets:
            return st.secrets["RAPIDAPI_KEY"]
    except Exception:
        pass

    key = os.getenv("RAPIDAPI_KEY")
    if key:
        return key

    raise RuntimeError("RAPIDAPI_KEY not found. Set it in Streamlit secrets or as an environment variable.")


# -----------------------
# Robust threaded fetch
# -----------------------

_EYECON_URL = "https://eyecon.p.rapidapi.com/api/v1/search"


def _parse_and_validate(original_number: str):
    """
    Returns:
      (original_number, (code, local_number), None) on success
      (original_number, None, error_string) on failure
    """
    try:
        sanitized = format_number(original_number)
        parsed = phonenumbers.parse(sanitized, None)  # Use None for global/international parsing
        if not phonenumbers.is_valid_number(parsed):
            return original_number, None, f"Invalid phone number: {sanitized}"

        code = str(parsed.country_code)
        local_number = str(parsed.national_number)
        return original_number, (code, local_number), None

    except NumberParseException:
        return original_number, None, f"Invalid phone number format: {original_number}"
    except Exception as e:
        return original_number, None, f"Parse error: {e}"


def _request_with_retries(
        session: requests.Session,
        headers: dict,
        code: str,
        local_number: str,
        max_retries: int = 4,
        base_backoff: float = 1.0,
):
    """
    Calls Eyecon endpoint with retries for 429 / transient errors.
    """
    params = {"code": code, "number": local_number}

    for attempt in range(max_retries + 1):
        try:
            resp = session.get(_EYECON_URL, headers=headers, params=params, timeout=(5, 25))

            # Rate limit
            if resp.status_code == 429:
                retry_after = resp.headers.get("Retry-After")
                wait = float(retry_after) if retry_after else (base_backoff * (2 ** attempt))
                time.sleep(min(wait, 60))
                continue

            # Transient server errors
            if 500 <= resp.status_code < 600:
                wait = base_backoff * (2 ** attempt)
                time.sleep(min(wait, 30))
                continue

            resp.raise_for_status()
            return resp.json()

        except (requests.Timeout, requests.ConnectionError):
            wait = base_backoff * (2 ** attempt)
            time.sleep(min(wait, 30))
        except requests.HTTPError:
            # Non-retriable HTTP errors (mostly 4xx other than 429)
            try:
                return {"status": False, "message": f"HTTP {resp.status_code}: {resp.text[:200]}"}
            except Exception:
                return {"status": False, "message": "HTTP error"}
        except Exception as e:
            return {"status": False, "message": f"Request error: {e}"}

    return {"status": False, "message": "Failed: retries exhausted"}


def _format_eyecon_response(response_data: dict):
    """
    Convert API JSON into your old 'result string' format.
    """
    try:
        if response_data.get("status"):
            data = response_data.get("data", {}) or {}

            full_name = data.get("fullName", "N/A")
            other_names = [n.get("name") for n in data.get("otherNames", []) if n.get("name")]
            facebook_url = (data.get("facebookID", {}) or {}).get("url", "")

            parts = [f"Full Name: {full_name}"]
            if other_names:
                parts.append("Other Names: " + ", ".join(other_names))
            if facebook_url:
                parts.append("Facebook: " + facebook_url)

            return " | ".join(parts)

        return f"Failed: {response_data.get('message', 'Unknown error')}"
    except Exception as e:
        return f"Failed: parse error {e}"


# -----------------------
# IMPORTANT: keep OLD def name
# -----------------------

def fetch_eyecon_results(
        numbers,
        cache_file="eyecon_cache.json",
        max_workers=6,
        save_every=10,
):
    """
    Fetch Eyecon API results for a list of numbers.
    Returns dict: {original_number: result_string}

    Faster than old version:
    - ThreadPoolExecutor for I/O parallelism
    - Session reuse
    - Retries with exponential backoff for 429/5xx/timeouts
    - Periodic cache writes instead of writing every call

    Tune:
      - max_workers: 4-8 is typical. If you get many 429, reduce it.
      - save_every: write cache every N completed fetches.
    """
    cache = load_cache(cache_file)
    cache_lock = threading.Lock()

    # Keep input order uniqueness without losing original mapping keys
    unique_numbers = list(dict.fromkeys(numbers))

    headers = {
        "x-rapidapi-key": _get_rapidapi_key(),
        "x-rapidapi-host": "eyecon.p.rapidapi.com",
    }

    results_dict = {}

    # Pre-parse + validate + filter cached
    jobs = []
    for num in unique_numbers:
        if num in cache:
            results_dict[num] = cache[num]
            continue

        orig, parsed, err = _parse_and_validate(num)
        if err:
            results_dict[orig] = err
            with cache_lock:
                cache[orig] = err
            continue

        code, local_number = parsed
        jobs.append((orig, code, local_number))

    # Nothing to fetch (all cached/invalid)
    if not jobs:
        save_cache(cache, cache_file)
        return results_dict

    session = requests.Session()

    completed = 0
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {
            executor.submit(_request_with_retries, session, headers, code, local): orig
            for (orig, code, local) in jobs
        }

        for fut in as_completed(future_map):
            orig = future_map[fut]
            try:
                response_data = fut.result()
                result = _format_eyecon_response(response_data)
            except Exception as e:
                result = f"API error: {e}"

            results_dict[orig] = result
            with cache_lock:
                cache[orig] = result

            completed += 1
            if completed % save_every == 0:
                with cache_lock:
                    save_cache(cache, cache_file)

    # Final flush
    with cache_lock:
        save_cache(cache, cache_file)

    return results_dict