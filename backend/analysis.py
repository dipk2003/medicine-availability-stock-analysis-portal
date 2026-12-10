from typing import Protocol
import pandas as pd
SIGNS={'opening':1,'receipt':1,'customer_return':1,'sale':-1,'supplier_return':-1,'adjustment':1}
def ledger_balance(rows): return sum(SIGNS[r.kind]*r.quantity for r in rows)
class QueryAdapter(Protocol):
    def match(self,query:str,catalogue:list): ...
class ApprovedDocumentAdapter(Protocol):
    """Future injection point. No OCR service or document upload is connected."""
    def extract_stock_rows(self,document:bytes,media_type:str)->list[dict]: ...
class DeterministicDemoAdapter:
    """Offline substring matching against a controlled catalogue. Not an AI model or OCR."""
    def match(self,query,catalogue):
        q=query.strip().casefold()
        return [m for m in catalogue if q in m.name.casefold() or q in m.hindi.casefold()] if q else catalogue
def forecast(rows):
    sales=[{'at':r.at[:10],'quantity':r.quantity} for r in rows if r.kind=='sale']
    if len({r['at'] for r in sales})<14: return {'available':False,'message':'Insufficient data: at least 14 distinct days with sales are required.'}
    frame=pd.DataFrame(sales).groupby('at').quantity.sum()
    avg=float(frame.tail(14).mean());sd=float(frame.tail(14).std())
    return {'available':True,'daily_mean':round(avg,1),'next_7_days':round(avg*7),'lower':max(0,round((avg-sd)*7)),'upper':round((avg+sd)*7),'days':len(frame),'message':'Deterministic trailing 14-day mean. Range is a descriptive variability band, not a calibrated prediction interval. Synthetic history; no medical advice.'}
