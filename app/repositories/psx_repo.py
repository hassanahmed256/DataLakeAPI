from typing import Optional

from sqlalchemy import text
from datetime import datetime

class PSXRepository:
    def __init__(self, db):
        self.db = db

    def fetch_sectors(self):
        query = text("SELECT * FROM Sectors")
        return self.db.execute(query).fetchall()

    def fetch_companies(self):
        query = text("SELECT * FROM Companies")
        return self.db.execute(query).fetchall()

    # ---------- SECTORS ----------
    def get_sector(self, name):
        return self.db.execute(
            text("SELECT Id FROM Sectors WHERE SectorName=:name"),
            {"name": name}
        ).fetchone()

    def create_sector(self, name):
        self.db.execute(
            text("INSERT INTO Sectors (SectorName) VALUES (:name)"),
            {"name": name}
        )
        self.db.commit()

    def get_or_create_sector(self, name):
        sector = self.get_sector(name)
        if sector:
            return sector.Id
        self.create_sector(name)
        return self.get_sector(name).Id

    # ---------- COMPANIES ----------
    def company_exists(self, symbol):
        return self.db.execute(
            text("SELECT 1 FROM Companies WHERE Symbol=:symbol"),
            {"symbol": symbol}
        ).fetchone() is not None

    def get_company_id(self, symbol):
        row = self.db.execute(
            text("SELECT id FROM Companies WHERE Symbol=:symbol"),
            {"symbol": symbol}
        ).fetchone()

        return row[0] if row else None

    def create_company(self, symbol, name, sector_id):
        self.db.execute(text("""
            INSERT INTO Companies (Symbol, CompanyName, SectorId)
            VALUES (:symbol, :name, :sector_id)
        """), {
            "symbol": symbol,
            "name": name,
            "sector_id": sector_id
        })
        self.db.commit()

    def get_equity_companies(self):
        return self.db.execute(text("""
            SELECT C.Symbol, C.CompanyName
            FROM Companies C
            JOIN Sectors S ON C.SectorId = S.Id
            WHERE S.SectorName NOT LIKE '%BOND%'
              AND S.SectorName NOT LIKE '%SUKUK%'
              AND S.SectorName NOT LIKE '%DEBT%'
              AND S.SectorName NOT LIKE '%GOV%'
              AND S.SectorName NOT LIKE '%TREASURY%'
              AND S.SectorName NOT LIKE '%PIB%'
        """)).fetchall()

    # ---------- REPORTS ----------
    def report_exists(self, symbol, year, frequency):
        return self.db.execute(text("""
            SELECT 1 FROM FinancialReports
            WHERE Symbol=:symbol AND Year=:year AND Frequency=:freq
        """), {
            "symbol": symbol,
            "year": year,
            "freq": frequency
        }).fetchone() is not None

    def save_report(self, symbol, company, year, frequency, pdf, companyid):
        self.db.execute(text("""
            INSERT INTO FinancialReports (Symbol, Company, Year, Frequency, PdfFile, CompanyId)
            VALUES (:symbol, :company, :year, :freq, :pdf, :companyid)
        """), {
            "symbol": symbol,
            "company": company,
            "year": year,
            "freq": frequency,
            "pdf": pdf,
            "companyid": companyid
        })
        self.db.commit()

    # Check if a failed report already exists
    def failed_report_exists(self, symbol, year, frequency):
        return self.db.execute(
            text("""
                SELECT 1 FROM FailedFinancialReports
                WHERE Symbol = :symbol AND Year = :year AND Frequency = :freq
            """),
            {"symbol": symbol, "year": year, "freq": frequency}
        ).fetchone() is not None

    def start_log(self, service_name: str) -> int:
        result = self.db.execute(
            text("""
                INSERT INTO ServiceExecutionLog (ServiceName, StartedAt, Status)
                OUTPUT INSERTED.Id
                VALUES (:name, :start, 'RUNNING')
            """),
            {"name": service_name, "start": datetime.now()}
        )
        log_id = result.scalar()
        self.db.commit()
        return log_id

    # 🔹 END SERVICE (UPDATE SAME ROW)
    def end_log(self, log_id: int, status: str, total: int, success: int, failed: int, error: str = None):
        self.db.execute(
            text("""
                UPDATE ServiceExecutionLog
                SET
                    EndedAt = :end,
                    Status = :status,
                    Total = :total,
                    Success = :success,
                    Failed = :failed,
                    ErrorMessage = :error
                WHERE Id = :id
            """),
            {
                "id": log_id,
                "end": datetime.now(),
                "status": status,
                "total": total,
                "success": success,
                "failed": failed,
                "error": error
            }
        )
        self.db.commit()

    def save_failed(self, symbol, company, year, frequency, url, reason):
        if not self.failed_report_exists(symbol, year, frequency):
            self.db.execute(
                text("""
                    INSERT INTO FailedFinancialReports
                    (Symbol, CompanyName, Year, Frequency, PdfUrl, Reason)
                    VALUES (:s, :c, :y, :f, :u, :r)
                """),
                {
                    "s": symbol,
                    "c": company,
                    "y": year,
                    "f": frequency,
                    "u": url,
                    "r": reason
                }
            )
            self.db.commit()

    def fetch_failed_records(self, year: Optional[int] = None):
        sql = "SELECT * FROM FailedFinancialReports"
        params = {}

        if year is not None:
            sql += " WHERE year = :year"
            params["year"] = year

        return self.db.execute(text(sql), params).fetchall()

    def get_report_pdf(self, symbol: str, year: int, frequency: str):
        result = self.db.execute(
            text("""
                SELECT PdfFile
                FROM FinancialReports
                WHERE Symbol = :symbol
                  AND Year = :year
                  AND Frequency = :frequency
            """),
            {
                "symbol": symbol,
                "year": year,
                "frequency": frequency
            }
        ).fetchone()

        return result[0] if result else None

    # Delete failed report after successful download
    def delete_failed(self, symbol, year, frequency):
        self.db.execute(
            text("""
                DELETE FROM FailedFinancialReports
                WHERE Symbol = :symbol AND Year = :year AND Frequency = :freq
            """),
            {"symbol": symbol, "year": year, "freq": frequency}
        )
        self.db.commit()
