"""Live weather verification and explicitly assumed schedule next-day forecast."""
import pandas as pd
from .config import REPORT_DIR, save_json
from .weather_service import fetch_historical_weather,fetch_weather_forecast
from .data_loader import load_dataset
from .feature_engineering import RAW
from .forecasting import predict_batch,predict_campus_energy

def main(force_refresh=False):
    tomorrow=pd.Timestamp.now(tz='Asia/Kolkata').normalize()+pd.Timedelta(days=1)
    report={'next_day':str(tomorrow.date()),'historical':{},'forecast':{},'force_refresh':force_refresh}
    for key,fn,date in [('historical',fetch_historical_weather,'2025-03-01'),('forecast',fetch_weather_forecast,str(tomorrow.date()))]:
        try:
            direct_error=None
            try:
                w=fn(date,date,force_refresh=True) if force_refresh else fn(date,date)
            except RuntimeError as exc:
                if not force_refresh: raise
                direct_error=str(exc); w=fn(date,date)
            cached=fn(date,date)
            report[key]={'status':'ok','source':w.attrs.get('source'),'cache_source':cached.attrs.get('source'),'rows':len(w),'alignment':bool(w.timestamp.diff().dropna().eq(pd.Timedelta(minutes=30)).all()),'cache_equal':bool(w.equals(cached))}
            if direct_error: report[key].update(status='cached fallback',direct_error=direct_error)
            if key=='forecast':
                d=load_dataset(); latest=d[d.timestamp.dt.day_of_week==tomorrow.day_of_week].timestamp.max().normalize()
                inputs=d[d.timestamp.dt.normalize()==latest][['timestamp']+RAW].copy()
                inputs['timestamp']=tomorrow+(inputs.timestamp-latest)
                inputs=inputs.drop(columns=['outdoor_temperature_c','relative_humidity_percent']).merge(w,on='timestamp',validate='many_to_one')
                assert len(inputs)==2400
                result=predict_campus_energy(inputs)
                save_json(REPORT_DIR/'next_day_weather_forecast.json',{'weather_source':w.attrs.get('source'),'schedule_assumption':f'Repeat latest matching weekday {latest.date()}; not confirmed future timetable','campus_intervals':result,'room_intervals':predict_batch(inputs),'campus_total_kwh':sum(x['predicted_energy_kwh'] for x in result)})
                report['next_day_forecast']='generated from cached weather' if w.attrs.get('source')=='open_meteo_cache' else 'generated'
                if w.attrs.get('source')=='open_meteo_cache':
                    report['cache_forecast']={'source':'open_meteo_cache','campus_total_kwh':sum(x['predicted_energy_kwh'] for x in result),'campus_intervals':len(result),'room_intervals':len(inputs),'schedule_assumption':f'Repeat latest matching weekday {latest.date()}; not confirmed future timetable','provenance':'Cached payload; not freshly retrieved in this attempt.'}
        except Exception as e:
            report[key]={'status':'failed','error':str(e)}
    report.setdefault('next_day_forecast','blocked: no verified API weather')
    save_json(REPORT_DIR/'weather_verification.json',report); print(report)
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live',action='store_true',help='Attempt fresh API calls before cache fallback')
    main(parser.parse_args().live)
