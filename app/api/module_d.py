from datetime import date
from decimal import Decimal

from fastapi import APIRouter
from pydantic import BaseModel

from app.reconciliation.models import SettlementFile, SettlementRecord
from app.reconciliation.service import ReconciliationService


class SettlementRecordIn(BaseModel):
    biller_reference: str
    amount: Decimal
    biller_status: str


class SettlementFileIn(BaseModel):
    biller: str
    business_date: date
    file_name: str
    records: list[SettlementRecordIn] = []


def build_router(reconciliation: ReconciliationService, notifications) -> APIRouter:
    router = APIRouter(prefix="/reconciliation", tags=["reconciliation"])

    @router.post("/settlement")
    def upload_settlement(body: SettlementFileIn):
        settlement = SettlementFile(
            biller=body.biller,
            business_date=body.business_date,
            file_name=body.file_name,
            records=tuple(
                SettlementRecord(r.biller_reference, r.amount, r.biller_status)
                for r in body.records
            ),
        )
        report = reconciliation.run(settlement)
        return {
            "biller": report.biller,
            "business_date": report.business_date.isoformat(),
            "matched": report.matched,
            "items": [
                {
                    "payment_id": i.payment_id,
                    "difference": i.difference,
                    "note": i.note,
                }
                for i in report.items
            ],
        }

    @router.get("/reports")
    def list_reports():
        return [
            {
                "biller": r.biller,
                "business_date": r.business_date.isoformat(),
                "matched": r.matched,
                "items": len(r.items),
            }
            for r in reconciliation.reports
        ]

    @router.get("/notifications")
    def list_notifications():
        return [
            {
                "id": n.id,
                "user_id": n.user_id,
                "payment_id": n.payment_id,
                "channel": n.channel,
                "status": n.status,
                "attempts": n.attempts,
            }
            for n in notifications.notifications
        ]

    return router