"""Generate presentation-ready Markdown and figures from actual saved results."""
from .config import REPORT_DIR, read_json, output

def main():
    f=read_json(REPORT_DIR/'forecast_metrics.json'); a=read_json(REPORT_DIR/'anomaly_metrics.json'); r=read_json(REPORT_DIR/'refinement_metrics.json'); w=read_json(REPORT_DIR/'weather_verification.json'); e=read_json(REPORT_DIR/'inference_examples.json')
    before,after=r['historical_test_before'],r['historical_test_after']; fresh=r['fresh_deployed']; t=f['test']['interval']; iso=a['isolation']; metrics=[('Room',t),('Building',f['test']['building_total']),('Campus',f['test']['campus_total'])]
    occupied_path=REPORT_DIR/'occupied_utilization_evaluation.json'
    occupied=read_json(occupied_path) if occupied_path.exists() else None
    if occupied and occupied.get('deployed'):
        after=occupied['evaluations']['historical_test']['after']
        fresh=occupied['evaluations']['locked_synthetic_test']['after']
    lines=['# CampusPulse | ML performance and handoff','Team GLITCH — Person 3 — 10 December 2026','**All campus energy and occupancy values are synthetic.** The original models are preserved; only detection thresholds and interval calibration were refined.','## Presentation summary',f'- 432,000 records, 50 rooms, 3 buildings; 302,400 train / 64,800 validation / 64,800 test.',f'- LightGBM room MAE **{t["mae"]:.4f} kWh**, campus R² **{metrics[-1][1]["r2"]:.4f}**.',f'- Combined retrospective F1 **{after["f1"]:.4f}**; unusual-consumption recall {before["category_recall"]["UNUSUAL_CONSUMPTION"]:.2%} → {after["category_recall"]["UNUSUAL_CONSUMPTION"]:.2%}.',f'- Fresh synthetic stress evaluation: {r["fresh_protocol"]["rows"]:,} rows, F1 {fresh["f1"]:.4f}; distribution shift remains severe.', f'- Weather verification: historical {w["historical"]["status"]}, forecast {w["forecast"]["status"]}; next day {w["next_day_forecast"]}.','## Forecast results','|Level|MAE kWh|RMSE kWh|WAPE %|R²|MAPE %|MAPE coverage|','|---|---:|---:|---:|---:|---:|---:|']
    for name,m in metrics: lines.append(f'|{name}|{m["mae"]:.4f}|{m["rmse"]:.4f}|{m["wape"]:.2f}|{m["r2"]:.4f}|{m["mape"]:.2f}|{m["mape_coverage"]:.2%}|')
    lines+=['MAPE excludes targets below 0.1 kWh. R² is explained variation, not accuracy.','|Baseline|MAE kWh|RMSE kWh|WAPE %|R²|','|---|---:|---:|---:|---:|']
    for name,b in f['test']['baselines'].items():
        m=b['baseline']; lines.append(f'|{name}|{m["mae"]:.4f}|{m["rmse"]:.4f}|{m["wape"]:.2f}|{m["r2"]:.4f}|')
    lines+=['![Baseline comparison](figures/baseline_comparison.png)','## Anomaly detection','|Evaluation|Precision|Recall|F1|ROC-AUC|PR-AUC|','|---|---:|---:|---:|---:|---:|']
    for name,m in [('Isolation Forest (historical test)',iso),('Combined before refinement',before),('Combined after refinement',after),('Fresh simulator',fresh),('2025 descriptive, not holdout',r['legacy_2025_descriptive_not_holdout'])]: lines.append(f'|{name}|{m["precision"]:.2%}|{m["recall"]:.2%}|{m["f1"]:.4f}|{m["roc_auc"]:.4f}|{m["pr_auc"]:.4f}|')
    lines+=['|Category|Before recall|After recall|','|---|---:|---:|']
    for k,v in after['category_recall'].items(): lines.append(f'|{k}|{before["category_recall"][k]:.2%}|{v:.2%}|')
    lines+=['![Category recall comparison](figures/refinement_comparison.png)','![Confusion matrix](figures/confusion_matrix.png)','## Prediction intervals','Nominal 90%; validation-calibrated half-hour absolute residual quantiles at each level.','|Scope|Empirical coverage|Average width kWh|','|---|---:|---:|']
    for k,m in [('Room',f['prediction_interval'])]+list(r['aggregate_intervals'].items()): lines.append(f'|{k}|{m["empirical_coverage"]:.2%}|{m["mean_width_kwh"]:.4f}|')
    lines+=['![Interval coverage](figures/aggregate_interval_coverage.png)','## SHAP','![SHAP importance](figures/shap_importance.png)','Top features: '+', '.join(f'{k} ({v:.4f})' for k,v in list(e['top_shap_features'].items())[:5]),f'Local example: expected {e["anomaly_incident"]["predicted_energy_kwh"]:.5f} kWh, observed {e["anomaly_incident"]["observed_energy_kwh"]:.5f} kWh. SHAP reconciliation error {e["shap_reconciliation_error_kwh"]:.3g} kWh. SHAP explains expected consumption, not physical causality.','## Weather verification',f'Historical: {w["historical"]["status"]}; forecast: {w["forecast"]["status"]}; next day: {w["next_day_forecast"]}. Cache, alignment and offline behavior verified with fixtures, not live API.','## Architecture','Dataset → validation → chronological split → preprocessing → LightGBM → residual + Isolation Forest + device/timetable/relative-residual evidence → incidents. Forecasts → calibrated intervals + SHAP → JSON inference → teammate FastAPI integration.','## Limitations','- New synthetic scenario uses a different seed and dates, not real data. Candidate frozen before that run; acceptance uses its F1, so a later revision requires a new seed. Historical test is retrospective.','- Missing device telemetry cannot establish individual device causes; legacy descriptive results include training records.','- The fresh simulator has lower detection performance; occupied unusual recall remains incomplete.','- No ASHRAE or real-campus validation. See the weather verification section for current connectivity.','- Half-hour aggregate bounds only; no calibrated hourly/daily/weekly bounds.','## Reproduce','From repository root: `ml\\.venv\\Scripts\\python.exe -m ml.refine_models`, `-m ml.verify_weather`, `-m ml.verify_models`, `-m pytest ml/tests -o cache_dir=ml/.pytest_cache`. See ../docs/ML_INTEGRATION_GUIDE.md for exact API signatures.']
    locked_path=REPORT_DIR/'locked_synthetic_evaluation.json'
    if locked_path.exists():
        locked=read_json(locked_path); b=locked['before']; c=locked['after']
        lines.extend(['## Locked second synthetic evaluation',
            'Independent simulator seed 18473, February 2027, 50,400 records. Thresholds frozen; no tuning or model changes after evaluation.',
            '|Metric|Original|Refined|','|---|---:|---:|',
            *[f'|{k}|{b[k]:.4f}|{c[k]:.4f}|' for k in ['precision','recall','f1']],
            '|Category|Rows|Recall before|Recall after|','|---|---:|---:|---:|',
            *[f'|{k}|{c["category_counts"][k]}|{b["category_recall"][k]:.2%}|{v:.2%}|' for k,v in c['category_recall'].items()],
            'This is a more demanding synthetic distribution, not validation on physical campus meters.'])
    if 'cache_forecast' in w:
        cached=w['cache_forecast']
        lines.extend(['## Cached-weather demonstration',f"Predicted campus energy: {cached['campus_total_kwh']:.2f} kWh across {cached['campus_intervals']} intervals and {cached['room_intervals']} room intervals.",cached['schedule_assumption'],cached['provenance']])
    challenger_path=REPORT_DIR/'retraining_comparison.json'
    if challenger_path.exists():
        ch=read_json(challenger_path)
        lines.extend(['## Challenger retraining','Both estimators retrained on augmented synthetic data; original deployment protected by a non-regression gate.',
            '|Evaluation|Model|MAE kWh|Precision|Recall|F1|Unusual recall|','|---|---|---:|---:|---:|---:|---:|'])
        for name,pair in ch['evaluations'].items():
            for model,data in pair.items():
                an=data['anomaly']; fc=data['forecast']
                lines.append(f'|{name}|{model}|{fc["mae"]:.4f}|{an["precision"]:.2%}|{an["recall"]:.2%}|{an["f1"]:.4f}|{an["category_recall"]["UNUSUAL_CONSUMPTION"]:.2%}|')
        lines.append('Release decision: '+ch['decision']+'. Challenger binaries are isolated from production; see retraining_comparison.json.')
    if occupied and occupied.get('deployed'):
        lines.extend(['## Occupied-hour utilization refinement','Selected on validation only; independent locked test seed 85221 (50,400 synthetic records). High utilization may exploit simulator saturation patterns. Original trained binaries unchanged.',
                      '|Evaluation|Stage|Unusual recall|Precision|Recall|F1|','|---|---|---:|---:|---:|---:|'])
        for name in ('historical_test','locked_synthetic_test'):
            for stage,m in occupied['evaluations'][name].items():
                lines.append(f'|{name}|{stage}|{m["category_recall"]["UNUSUAL_CONSUMPTION"]:.2%}|{m["precision"]:.2%}|{m["recall"]:.2%}|{m["f1"]:.4f}|')
    test=REPORT_DIR/'test_results.txt'
    if test.exists(): lines.extend(['## Automated verification','```',test.read_text(encoding='utf-8').strip(),'```'])
    output(REPORT_DIR/'HACKATHON_ML_REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    keys=list(after['category_recall']); y=np.arange(len(keys)); fig,ax=plt.subplots(figsize=(9,6)); ax.barh(y-.2,[before['category_recall'][k] for k in keys],.4,label='Before'); ax.barh(y+.2,[after['category_recall'][k] for k in keys],.4,label='After'); ax.set(yticks=y,yticklabels=keys,xlim=(0,1),xlabel='Recall (fraction)'); ax.legend(); fig.tight_layout(); fig.savefig(output(REPORT_DIR/'figures/refinement_comparison.png')); plt.close(fig)
    scopes={'room':f['prediction_interval'],**r['aggregate_intervals']}; fig,ax=plt.subplots(); ax.bar(list(scopes),[v['empirical_coverage']*100 for v in scopes.values()]); ax.axhline(90,ls='--',color='black',label='Nominal 90%'); ax.set(ylim=(0,100),ylabel='Coverage (%)'); ax.legend(); fig.tight_layout(); fig.savefig(output(REPORT_DIR/'figures/aggregate_interval_coverage.png')); plt.close(fig)
if __name__=='__main__': main()
