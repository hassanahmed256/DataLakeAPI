import requests
import re
import time
import random
from typing import List, Optional
from app.repositories.psx_repo import PSXRepository

from app.utils.downloader import PSXPDFDownloader

API_URL = "https://financials.psx.com.pk/annQtrStmts.php"
BASE_URL = "https://financials.psx.com.pk/"
COMPANIES_API_URL = "https://dps.psx.com.pk/symbols"


class PSXService:
    def __init__(self, db):
        self.repo = PSXRepository(db)

    # ---------- READ APIs ----------

    def get_sectors(self):
        rows = self.repo.fetch_sectors()
        return [dict(r._mapping) for r in rows]

    def get_companies(self):
        rows = self.repo.fetch_companies()
        return [dict(r._mapping) for r in rows]

    # ---------- WRITE / SYNC ----------

    def sync_companies(self):
        companies = requests.get(COMPANIES_API_URL).json()

        for c in companies:
            if not c.get("symbol") or not c.get("name"):
                continue

            sector_id = self.repo.get_or_create_sector(c.get("sectorName"))

            if self.repo.company_exists(c["symbol"]):
                continue

            self.repo.create_company(
                c["symbol"],
                c["name"],
                sector_id
            )

    def download_reports(self, years: List[int], frequencies: List[str]):

        log_id = self.repo.start_log("PSX_DOWNLOAD_REPORTS")
        total = 0
        failed = 0

        try:
            companies = self.repo.get_equity_companies()

            for year in years:
                for frequency in frequencies:
                    for symbol, company in companies:
                        total += 1

                        # Skip if report already exists
                        if self.repo.report_exists(symbol, year, frequency):
                            continue

                        payload = {
                            "smbCode": symbol,
                            "name": "get_comp_y_data",
                            "year": year
                        }

                        try:
                            data = requests.post(API_URL, data=payload, timeout=30).json()
                        except Exception as ex:
                            failed += 1
                            self.repo.save_failed(symbol, company, year, frequency, None, str(ex))
                            continue

                        # Find the target report for the frequency
                        target = next(
                            (x for x in data if frequency in x.get("Reports", "")),
                            None
                        )

                        if not target:
                            failed += 1
                            self.repo.save_failed(symbol, company, year, frequency, None, "Report not found")
                            continue

                        match = re.search(r'href="([^"]+)"', target["Reports"])
                        if not match:
                            failed += 1
                            self.repo.save_failed(symbol, company, year, frequency, None, "Invalid report link")
                            continue

                        pdf_url = BASE_URL + match.group(1)
                        pdf = PSXPDFDownloader().download_pdf(pdf_url)

                        if not pdf:
                            failed += 1
                            self.repo.save_failed(symbol, company, year, frequency, pdf_url, "Download failed")
                            continue

                        # Save the report
                        self.repo.save_report(
                            symbol=symbol,
                            company=company,
                            year=year,
                            frequency=frequency,
                            pdf=pdf,
                            companyid=self.repo.get_company_id(symbol)
                        )

                        # Delete from failed table if it was previously failed
                        self.repo.delete_failed(symbol, year, frequency)

                        # Random sleep to avoid overwhelming server
                        time.sleep(random.uniform(0.5, 1.2))

            self.repo.end_log(
                log_id,
                status="SUCCESS",
                total=total,
                success=total - failed,
                failed=failed
            )

        except Exception as ex:
            self.repo.end_log(
                log_id,
                status="FAILED",
                total=total,
                success=total - failed,
                failed=failed,
                error=str(ex)
            )
            raise

    def get_failed_reports(self, year: Optional[int] = None):
        rows = self.repo.fetch_failed_records(year)
        if not rows:
            return {"message": "No record found"}
        return [dict(r._mapping) for r in rows]

    def get_pdf(self, symbol: str, year: int, frequency: str):
        pdf = self.repo.get_report_pdf(symbol, year, frequency)

        if not pdf:
            raise ValueError("PDF not found")

        return pdf

    def retry_failed_reports(self):
        log_id = self.repo.start_log("PSX_RETRY_FAILED_REPORTS")

        total = 0
        success = 0
        failed = 0

        try:
            failed_reports = self.repo.fetch_failed_records()

            downloader = PSXPDFDownloader()

            for row in failed_reports:
                total += 1

                symbol = row.Symbol
                company = row.CompanyName
                year = row.Year
                frequency = row.Frequency
                pdf_url = row.PdfUrl

                pdf = downloader.download_pdf(pdf_url)

                if not pdf:
                    failed += 1
                    continue

                # Save into main table
                self.repo.save_report(
                    symbol=symbol,
                    company=company,
                    year=year,
                    frequency=frequency,
                    pdf=pdf,
                    companyid=self.repo.get_company_id(symbol)
                )

                # Remove from failed table
                self.repo.delete_failed(symbol, year, frequency)

                success += 1

            self.repo.end_log(
                log_id,
                status="SUCCESS",
                total=total,
                success=success,
                failed=failed
            )

        except Exception as ex:
            self.repo.end_log(
                log_id,
                status="FAILED",
                total=total,
                success=success,
                failed=failed,
                error=str(ex)
            )
            raise
