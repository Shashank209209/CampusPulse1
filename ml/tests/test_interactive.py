"""Read-only interactive CLI tests using the actual saved deployment bundle."""
import pytest
from ml import test_models_interactive as cli

def test_inventory_and_metrics():
    inv=cli.inventory()
    assert inv['primary_trained_models']==2
    assert inv['LightGBM']['input_features']==26
    assert inv['Isolation Forest']['input_features']==9
    assert inv['Isolation Forest']['trees']==150
    assert cli.forecast_report()['test']['interval']['mse_kwh_squared_derived_from_saved_rmse']>0
    metrics=cli.inf.get_model_metrics()['anomaly_detection']
    for key in ('isolation','combined'):
        out=cli.classification(metrics[key])
        assert 0<=out['balanced_accuracy']<=1
        assert 0<=out['classification_accuracy']<=1
    assert cli.comparison()['decision']=='retain original models'
    assert cli.independent()['locked_second']['protocol']['rows']==50400

def test_menu_and_historical_replay(monkeypatch,capsys):
    # blank input selects an available default; invalid menu and room return safely.
    entries=iter(['99','9','INVALID','9','','','','10','','','','11','','',
                  '12','1','','','','13','1','','','','','14','','','','17'])
    monkeypatch.setattr('builtins.input',lambda prompt:next(entries))
    assert cli.main()==0
    out=capsys.readouterr().out
    assert 'Invalid selection' in out and 'Invalid Room ID' in out
    assert 'HISTORICAL SYNTHETIC REPLAY' in out
    assert '"scope": "campus"' in out and '"scope": "B01"' in out
    assert 'shap_contributions' in out and 'Exiting CampusPulse' in out
    assert 'Unable to complete selection:' in out

@pytest.mark.parametrize('scenario',['normal','ac','computer','lights','occupied'])
def test_hypothetical_scenario(scenario):
    base=cli.eligible_hypothetical(cli.dataset(),scenario).iloc[0]
    row=cli.hypothetical_row(base,scenario)
    assert row.observed_energy_kwh<=row.installed_power_kw*.5+1e-9
    assert row.observed_energy_kwh>=base.observed_energy_kwh
    assert base.equals(cli.eligible_hypothetical(cli.dataset(),scenario).iloc[0])
    result=cli.room_details(row,True)
    assert result['mode'].startswith('HYPOTHETICAL')
    assert 'dataset_label' not in result and 'detected' in result
    assert result['lower_prediction_bound_kwh']<=result['predicted_energy_kwh']<=result['upper_prediction_bound_kwh']
    assert result['shap']['shap_contributions']

def test_weather_failure(monkeypatch,capsys):
    def offline(*args): raise RuntimeError('test offline')
    monkeypatch.setattr(cli.inf,'fetch_historical_weather',offline)
    monkeypatch.setattr(cli.inf,'fetch_weather_forecast',offline)
    cli.weather()
    out=capsys.readouterr().out
    assert 'Historical direct request failed' in out and 'Forecast direct request failed' in out
    assert 'No usable fallback' in out

def test_missing_artifact(monkeypatch,capsys):
    def missing(): raise FileNotFoundError('test model missing')
    monkeypatch.setattr(cli,'selected_models',missing)
    assert cli.main()==1
    assert 'Cannot load deployment models' in capsys.readouterr().out

def test_date_retry_and_numbered_selection(monkeypatch,capsys):
    d=cli.dataset()
    entries=iter(['R001','2026-12-11','?','1','00:00'])
    monkeypatch.setattr('builtins.input',lambda prompt:next(entries))
    rows=cli.select_rows(d)
    assert str(rows.timestamp.iloc[0].date())=='2025-01-01'
    out=capsys.readouterr().out
    assert 'Date unavailable' in out and '2025-03-31' in out and '2026-09-03' in out

def test_date_indian_format(monkeypatch):
    entries=iter(['R001','05/11/2026','00:00'])
    monkeypatch.setattr('builtins.input',lambda prompt:next(entries))
    rows=cli.select_rows(cli.dataset())
    assert str(rows.timestamp.iloc[0].date())=='2026-11-05'
