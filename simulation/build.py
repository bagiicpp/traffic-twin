"""Build the SUMO scenarios for the Luzern corridor (FD104 -> FD105 -> FD106 -> FD107).

Steps: net (static + actuated variants) -> detector-to-lane mapping -> day/window selection
-> real UTD19 demand via routeSampler -> ML (Webster) signal programs per 15-minute window.
Run:  uv run python simulation/build.py
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import sumo
import sumolib

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
SUMO_BIN = Path(sumo.SUMO_HOME) / 'bin'
TOOLS = Path(sumo.SUMO_HOME) / 'tools'
NET_DIR, SCEN_DIR = ROOT / 'net', ROOT / 'scenarios'
OSM = PROJECT / 'TrafficTwin_SUMO' / 'Luzern_Demo' / 'osm_bbox.osm.xml.gz'
RAW = Path(os.environ.get('TRAFFIC_TWIN_DATA_DIR', Path.home() / 'Datasets')) / 'luzern_raw.parquet'
FORECASTS = ROOT / 'data' / 'forecasts_15m_test.parquet'
BBOX = '8.3000,47.0465,8.3082,47.0515'  # corridor plus ~80 m margin
FDS = ('ig11FD104', 'ig11FD105', 'ig11FD106', 'ig11FD107')
TEST_START = pd.Timestamp('2015-11-07')
WINDOW = pd.Timedelta(hours=2)
SLOT = pd.Timedelta(minutes=15)
NOISE_SD = 0.3     # relative forecast error for the degraded-model scenario
SEED = 42


def run(cmd):
    print('$', ' '.join(map(str, cmd))[:200], flush=True)
    subprocess.run([str(c) for c in cmd], check=True)


def build_nets():
    NET_DIR.mkdir(parents=True, exist_ok=True)
    common = ['--osm-files', OSM, '--keep-edges.in-geo-boundary', BBOX,
              '--keep-edges.by-vclass', 'passenger', '--remove-edges.isolated', '--geometry.remove',
              '--ramps.guess', '--junctions.join', '--tls.guess-signals', '--tls.join', '--edges.join',
              '--osm.turn-lanes', '--no-turnarounds.tls', '--output.street-names', '--no-warnings']
    for kind in ('static', 'actuated'):
        run([SUMO_BIN / 'netconvert', *common, '--tls.default-type', kind, '-o', NET_DIR / f'{kind}.net.xml'])
    static, actuated = (sumolib.net.readNet(NET_DIR / f'{k}.net.xml', withPrograms=True) for k in ('static', 'actuated'))
    for tls in static.getTrafficLights():
        a = [p.state for p in actuated.getTLS(tls.getID()).getPrograms()['0'].getPhases()]
        s = [p.state for p in tls.getPrograms()['0'].getPhases()]
        assert a == s, f'{tls.getID()}: static and actuated phase structures differ'
    return actuated


def map_detectors(net):
    """Detector -> (lane edge for counts, TLS incoming edge for forecasts)."""
    dets = pd.read_csv(PROJECT / 'data' / 'detectors.csv')
    dets = dets[dets.detid.str.split('_').str[0].isin(FDS)]
    rows = []
    for d in dets.itertuples():
        x, y = net.convertLonLat2XY(d.long, d.lat)
        near = sorted(net.getNeighboringLanes(x, y, 12), key=lambda t: t[1])
        if not near:
            continue
        lane = near[0][0]
        edge = lane.getEdge()
        hops = 0
        while edge.getTLS() is None and hops < 3 and len(edge.getOutgoing()) == 1:
            edge, hops = next(iter(edge.getOutgoing())), hops + 1
        rows.append({'detid': d.detid, 'road': d.road, 'count_edge': lane.getEdge().getID(),
                     'tls_edge': edge.getID() if edge.getTLS() else None,
                     'tls': edge.getTLS().getID() if edge.getTLS() else None,
                     'x': x, 'y': y})
    mapping = pd.DataFrame(rows)
    print(mapping.groupby('tls', dropna=False).detid.apply(list).to_string())
    return mapping


def load_counts(detids):
    q = f"""select detid, day, interval, flow from '{RAW}'
            where detid in ({','.join(repr(d) for d in detids)}) and day >= '{TEST_START.date()}'
            and error is null and flow between 0 and 99998 and interval % 180 = 0"""
    raw = duckdb.sql(q).df()
    raw['timestamp'] = pd.to_datetime(raw.day) + pd.to_timedelta(raw.interval, unit='s')
    # Conflicting duplicates are dropped, as in notebook 07.
    raw = raw.groupby(['detid', 'timestamp']).flow.agg(['min', 'nunique'])
    raw = raw.loc[raw['nunique'].eq(1), 'min'].rename('flow').reset_index()
    return raw.pivot(index='timestamp', columns='detid', values='flow')


def pick_days(counts, forecasts, mapping):
    """Two workdays + one weekend day, each with its busiest fully observed 2-hour window."""
    cal = pd.read_csv(PROJECT / 'data' / 'luzern_calendar_2015.csv', parse_dates=['date']).set_index('date')
    tls_dets = mapping.dropna(subset=['tls']).detid
    tls_dets = [d for d in tls_dets if d in counts.columns]
    have_fc = forecasts.set_index(['timestamp', 'detid']).index
    fc_dets = sorted(set(forecasts.detid) & set(tls_dets))  # detectors the model covers
    candidates = []
    for day, part in counts.groupby(counts.index.normalize()):
        grid = pd.date_range(day, day + pd.Timedelta(days=1), freq='3min', inclusive='left')
        part = part.reindex(grid)[tls_dets]
        # NaN unless >= 90 % of detectors reported; incomplete edges get no count constraint later.
        total = part.sum(axis=1, min_count=int(0.9 * len(tls_dets)))
        busy = total.rolling(WINDOW // pd.Timedelta(minutes=3)).sum()  # NaN if any gap in window
        busy.index = busy.index - WINDOW + pd.Timedelta(minutes=3)      # label = window start
        for start in busy.dropna().sort_values(ascending=False).index[:20]:
            if start.minute % 15:
                continue
            origins = pd.date_range(start, start + WINDOW, freq=SLOT, inclusive='left')
            coverage = np.mean([(o, d) in have_fc for o in origins for d in fc_dets])
            if coverage >= 0.8:
                candidates.append({'day': day, 'start': start, 'volume': busy[start], 'forecast_coverage': coverage,
                                   'workday': bool(cal.is_workday.get(day, 0)), 'weekend': bool(cal.is_weekend.get(day, 0))})
                break
    c = pd.DataFrame(candidates).sort_values('volume', ascending=False)
    chosen = pd.concat([c[c.workday].head(2), c[c.weekend].head(1)])
    assert len(chosen) == 3, f'Not enough complete days: {c}'
    print(chosen.to_string())
    return chosen


def write_demand(scen, net, counts, mapping, start, scale):
    """Edge counts per 15 min (UTD19 flow is veh/h per 3-min reading -> /20 vehicles)."""
    window = counts.loc[start:start + WINDOW - pd.Timedelta(minutes=3)]
    lines = ['<data>']
    for k in range(WINDOW // SLOT):
        part = window.loc[start + k * SLOT:start + (k + 1) * SLOT - pd.Timedelta(minutes=3)]
        lines.append(f'  <interval id="{k}" begin="{k * 900}" end="{(k + 1) * 900}">')
        for edge, dets in mapping.groupby('count_edge').detid:
            vals = part[[d for d in dets if d in part.columns]]
            if vals.notna().all().all() and len(vals.columns):
                lines.append(f'    <edge id="{edge}" entered="{vals.sum().sum() / 20 * scale:.0f}"/>')
        lines.append('  </interval>')
    lines.append('</data>')
    (scen / 'counts.xml').write_text('\n'.join(lines))
    candidates = NET_DIR / 'candidates.rou.xml'
    if not candidates.exists():
        run([sys.executable, TOOLS / 'randomTrips.py', '-n', NET_DIR / 'actuated.net.xml', '-r', candidates,
             '-o', NET_DIR / 'candidates.trips.xml', '-e', 20000, '-p', 1, '--fringe-factor', 20,
             '--min-distance', 150, '--seed', SEED, '--validate', '--remove-loops'])
    run([sys.executable, TOOLS / 'routeSampler.py', '-r', candidates, '-d', scen / 'counts.xml',
         '-o', scen / 'routes.rou.xml', '--seed', SEED, '--prefix', 'v',
         '--attributes', 'departLane="best" departSpeed="max"', '--mismatch-output', scen / 'mismatch.xml'])


def ml_programs(net, mapping, forecasts, start, column='predicted_count_15m', noise_rng=None):
    """One actuated program per TLS and 15-min slot. The forecast only redistributes the cameras'
    max-green budget between phases (share of predicted critical-lane flow); total capacity is kept."""
    fc = forecasts.set_index(['timestamp', 'detid'])[column]
    out, wauts, log = ['<additional>'], [], []
    for tls in net.getTrafficLights():
        dets = mapping[mapping.tls == tls.getID()]
        if dets.empty:
            continue
        phases = tls.getPrograms()['0'].getPhases()
        links = {idx: in_lane.getEdge().getID() for in_lane, _, idx in tls.getConnections()}
        actuated = [i for i, p in enumerate(phases) if p.minDur not in (None, -1) and p.maxDur not in (None, -1)
                    and p.minDur != p.maxDur and 'G' in p.state]
        wauts.append(f'  <WAUT id="w_{tls.getID()}" refTime="0" startProg="ml_0">')
        for k in range(WINDOW // SLOT):
            origin = start + k * SLOT
            per_edge = {}
            for edge_id, group in dets.groupby('tls_edge').detid:
                vals = [fc.get((origin, d)) for d in group]
                vals = [v for v in vals if v is not None and np.isfinite(v)]
                if vals:  # mean over reporting detectors = per-lane flow on that approach
                    per_edge[edge_id] = float(np.mean(vals))
            if noise_rng is not None:
                per_edge = {e: max(0.0, q * (1 + noise_rng.normal(0, NOISE_SD))) for e, q in per_edge.items()}
            demand = {}
            for i in actuated:
                q = [per_edge[links[j]] for j, c in enumerate(phases[i].state) if c == 'G' and links.get(j) in per_edge]
                if q:
                    demand[i] = max(q)
            max_dur = {i: phases[i].maxDur for i in actuated}
            if len(demand) >= 2 and sum(demand.values()) > 0:
                budget = sum(phases[i].maxDur for i in demand)
                total = sum(demand.values())
                for i, q in demand.items():
                    max_dur[i] = float(np.clip(round(budget * q / total), 15, 90))
            log.append({'tls': tls.getID()[:30], 'slot': k, 'phases_with_forecast': len(demand),
                        'maxDur': [max_dur[i] for i in actuated]})
            out.append(f'  <tlLogic id="{tls.getID()}" type="actuated" programID="ml_{k}" offset="0">')
            for i, p in enumerate(phases):
                extra = f' minDur="{p.minDur:g}" maxDur="{max_dur[i]:g}"' if i in max_dur else (
                    f' minDur="{p.minDur:g}" maxDur="{p.maxDur:g}"' if p.minDur not in (None, -1) else '')
                dur = min(p.duration, max_dur[i]) if i in max_dur else p.duration
                out.append(f'    <phase duration="{dur:g}" state="{p.state}"{extra}/>')
            out.append('  </tlLogic>')
            if k:
                wauts.append(f'    <wautSwitch time="{k * 900}" to="ml_{k}"/>')
        wauts.append('  </WAUT>')
        wauts.append(f'  <wautJunction wautID="w_{tls.getID()}" junctionID="{tls.getID()}"/>')
    return '\n'.join(out + wauts + ['</additional>']), pd.DataFrame(log)


def main():
    net = build_nets()
    mapping = map_detectors(net)
    mapping.to_csv(NET_DIR / 'detector_mapping.csv', index=False)
    counts = load_counts(mapping.detid.tolist())
    forecasts = pd.read_parquet(FORECASTS)
    forecasts = forecasts[forecasts.detid.isin(mapping.detid)]
    days = pick_days(counts, forecasts, mapping)
    # Rule fixed before looking at ML results: largest 0.05 step at which fixed-time (vanilla) stays
    # under 2 % teleports on the heaviest chosen day. The OSM-guessed net jams above ~0.57.
    scale = float(os.environ.get('DEMAND_SCALE', 0.55))
    meta = []
    for label, row in zip(['workday1', 'workday2', 'weekend'], days.itertuples()):
        scen = SCEN_DIR / label
        scen.mkdir(parents=True, exist_ok=True)
        write_demand(scen, net, counts, mapping, row.start, scale)
        for name, column, rng in [('ml', 'predicted_count_15m', None),
                                  ('ml_noise', 'predicted_count_15m', np.random.default_rng(SEED)),
                                  ('oracle', 'count_target_15m', None)]:  # oracle: diagnostic only
            xml, log = ml_programs(net, mapping, forecasts, row.start, column, rng)
            (scen / f'{name}.add.xml').write_text(xml)
            log.to_csv(scen / f'{name}_plan.csv', index=False)
        meta.append({'id': label, 'date': str(row.day.date()), 'start': str(row.start), 'scale': scale})
    (SCEN_DIR / 'scenarios.json').write_text(json.dumps(meta, indent=2))


if __name__ == '__main__':
    main()
