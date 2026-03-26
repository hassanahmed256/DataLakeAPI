import requests
import time
import random
import logging
from requests.exceptions import (
    ChunkedEncodingError,
    ConnectionError,
    Timeout,
    HTTPError,
    RequestException
)

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "X-Requested-With": "XMLHttpRequest"
}

logger = logging.getLogger(__name__)


class PSXPDFDownloader:

    def download_pdf(self, pdf_url, retries=5):
        for attempt in range(1, retries + 1):
            try:
                with requests.get(
                    pdf_url,
                    headers=HEADERS,
                    stream=True,
                    timeout=30
                ) as r:

                    # Raise exception for HTTP errors
                    r.raise_for_status()

                    return b"".join(r.iter_content(4096))

            except HTTPError as e:
                status = getattr(e.response, "status_code", None)

                # Retry only for server-side errors
                if status in (500, 502, 503, 504):
                    logger.warning(
                        f"Server error {status} on {pdf_url} "
                        f"(Attempt {attempt}/{retries})"
                    )
                else:
                    logger.error(
                        f"Non-retryable HTTP error {status} on {pdf_url}"
                    )
                    return None

            except (ChunkedEncodingError, ConnectionError, Timeout) as e:
                logger.warning(
                    f"Connection error on {pdf_url} "
                    f"(Attempt {attempt}/{retries})"
                )

            except RequestException as e:
                logger.error(
                    f"Unexpected request error on {pdf_url}: {str(e)}"
                )
                return None

            # Exponential backoff + jitter
            sleep_time = (2 ** (attempt - 1)) + random.uniform(0.5, 1.5)
            time.sleep(sleep_time)

        logger.error(f"Failed after {retries} attempts: {pdf_url}")
        return None
