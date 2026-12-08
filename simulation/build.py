"""Build the SUMO scenarios: three separate Luzern intersections x three days (docs/adr/0001).

Per intersection: net from its OSM extract (static + actuated variants) -> detector-to-lane mapping.
Then common days/windows -> real UTD19 demand via routeSampler -> per mode only the centre signal changes:
cameras = actuated program, ml = forecast-planned programs per 15-minute window.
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
OSM_DIR = ROOT / 'osm'  # Overpass extracts, © OpenStreetMap contributors (ODbL)
RAW = Path(os.environ.get('TRAFFIC_TWIN_DATA_DIR', Path.home() / 'Datasets')) / 'luzern_raw.parquet'
FORECASTS = ROOT / 'data' / 'forecasts_15m_test.parquet'
# id -> (name, tls join distance m, demand scale). Scale rule, fixed before looking at ML results: largest
# 0.05 step at which fixed-time (vanilla) stays under 2 % teleports on every chosen day (3 seeds).
INTERSECTIONS = {
    'FD106': ('Pilatusstrasse–Obergrundstrasse', 20, 0.45),
    'FD104': ('Pilatusstrasse–Hirschmattstrasse', 20, 0.75),
    'FD203': ('Alpenstrasse–Stadthofstrasse', 20, 0.45),
}
RADIUS = 200  # m of network kept around the intersection
# Actuated control as in Swiss practice, City of Bern HB LSA BE V2.1 (Dec 2025):
MIN_GREEN = 4      # s, vehicle minimum green (Mindestfreigabezeit P), Table 36
GAP = 3.0          # s gap time; detector placed GAP s of travel before the stop line, Annex C Table 8.
                   # shortcut: Bern uses 2.5 s on side roads; one value for all approaches here.
FAILURE_LEVELS = (0.2, 0.4)  # share of the centre's detected lanes whose detector fails
PERMANENT_CALL = 1000        # s; failed detector keeps calling (Daueranmeldung), HB LSA BE §13.8
DAYS = ('workday1', 'workday2', 'weekend')
TEST_START = pd.Timestamp('2015-11-07')
WINDOW = pd.Timedelta(hours=2)
SLOT = pd.Timedelta(minutes=15)
NOISE_SD = 0.3     # relative forecast error for the degraded-model scenario
SEED = 42


def run(cmd):
    print('$', ' '.join(map(str, cmd))[:200], flush=True)
    subprocess.run([str(c) for c in cmd], check=True)


def detectors(fd):
    dets = pd.read_csv(PROJECT / 'data' / 'detectors.csv')
    return dets[dets.detid.str.split('_').str[0] == f'ig11{fd}']


def build_nets(fd, net_dir):
    net_dir.mkdir(parents=True, exist_ok=True)
    dets = detectors(fd)
    lat, lon = dets.lat.mean(), dets.long.mean()
    dlat, dlon = RADIUS / 111320, RADIUS / (111320 * np.cos(np.radians(lat)))
    bbox = f'{lon - dlon:.5f},{lat - dlat:.5f},{lon + dlon:.5f},{lat + dlat:.5f}'
    common = ['--osm-files', OSM_DIR / f'{fd}.osm.xml', '--keep-edges.in-geo-boundary', bbox,
              '--keep-edges.by-vclass', 'passenger', '--remove-edges.isolated', '--geometry.remove',
              '--ramps.guess', '--junctions.join', '--tls.guess-signals', '--tls.join', '--edges.join',
              '--tls.join-dist', INTERSECTIONS[fd][1],
              '--osm.turn-lanes', '--no-turnarounds.tls', '--output.street-names', '--no-warnings']
    for kind in ('static', 'actuated'):
        run([SUMO_BIN / 'netconvert', *common, '--tls.default-type', kind, '-o', net_dir / f'{kind}.net.xml'])
    static, actuated = (sumolib.net.readNet(net_dir / f'{k}.net.xml', withPrograms=True) for k in ('static', 'actuated'))
    for tls in static.getTrafficLights():
        a = [p.state for p in actuated.getTLS(tls.getID()).getPrograms()['0'].getPhases()]
        s = [p.state for p in tls.getPrograms()['0'].getPhases()]
        assert a == s, f'{tls.getID()}: static and actuated phase structures differ'
        # Max greens come from the fixed-time plan (HB LSA BE: maximale Freigabezeiten aus dem FZEP).
        for pa, ps in zip(actuated.getTLS(tls.getID()).getPrograms()['0'].getPhases(), tls.getPrograms()['0'].getPhases()):
            if pa.maxDur not in (None, -1):
                pa.minDur = MIN_GREEN
                pa.maxDur = max(ps.duration, MIN_GREEN)
    return actuated


def map_detectors(net, fd):
    """Detector -> (lane edge for counts, centre-TLS incoming edge for forecasts).
    The centre is the signal most detectors lead to; links to neighbour signals are dropped, so only it changes."""
    rows = []
    for d in detectors(fd).itertuples():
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
    center = mapping.tls.mode()[0]
    mapping.loc[mapping.tls != center, ['tls', 'tls_edge']] = None
    return mapping, center


def actuation_params(failed=()):
    return [f'    <param key="detector-gap" value="{GAP}"/>', f'    <param key="max-gap" value="{GAP}"/>'] + [
        f'    <param key="max-gap:{lane}" value="{PERMANENT_CALL}"/>' for lane in failed]


def failed_lanes(net, center):
    """Nested lane sets per failure level (40 % includes the 20 % lanes), fixed by SEED."""
    tls = net.getTLS(center)
    lanes = sorted({a.getID() for a, _, i in tls.getConnections()})
    order = np.random.default_rng(SEED).permutation(lanes).tolist()
    return {level: order[:round(level * len(lanes))] for level in FAILURE_LEVELS}


def cameras_program(net, center, failed=(), program='cameras'):
    """The centre's actuated program; loaded on top of the static net it replaces the fixed-time plan."""
    out = ['<additional>', f'  <tlLogic id="{center}" type="actuated" programID="{program}" offset="0">']
    for p in net.getTLS(center).getPrograms()['0'].getPhases():
        dur = f' minDur="{p.minDur:g}" maxDur="{p.maxDur:g}"' if p.minDur not in (None, -1) else ''
        out.append(f'    <phase duration="{p.duration:g}" state="{p.state}"{dur}/>')
    return '\n'.join(out + actuation_params(failed) + ['  </tlLogic>', '</additional>'])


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


def day_windows(counts, forecasts, mapping):
    """Per day, the busiest fully observed 2-hour window at the centre with >= 80 % forecast coverage."""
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
                candidates.append({'day': day, 'start': start, 'volume': busy[start], 'forecast_coverage': coverage})
                break
    return pd.DataFrame(candidates).set_index('day')


def pick_days(windows):
    """Two workdays + one weekend day valid at every intersection, busiest relative to each one's peak."""
    cal = pd.read_csv(PROJECT / 'data' / 'luzern_calendar_2015.csv', parse_dates=['date']).set_index('date')
    score = pd.concat([w.volume / w.volume.max() for w in windows.values()], axis=1).dropna().sum(axis=1)
    score = score.sort_values(ascending=False)
    work = [d for d in score.index if cal.is_workday.get(d, 0)][:2]
    weekend = [d for d in score.index if cal.is_weekend.get(d, 0)][:1]
    assert len(work) == 2 and len(weekend) == 1, f'Not enough common complete days: {score}'
    return work + weekend


def write_demand(scen, net_dir, counts, mapping, start, scale):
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
    candidates = net_dir / 'candidates.rou.xml'
    if not candidates.exists():
        run([sys.executable, TOOLS / 'randomTrips.py', '-n', net_dir / 'actuated.net.xml', '-r', candidates,
             '-o', net_dir / 'candidates.trips.xml', '-e', 20000, '-p', 1, '--fringe-factor', 20,
             '--min-distance', 150, '--seed', SEED, '--validate', '--remove-loops'])
    run([sys.executable, TOOLS / 'routeSampler.py', '-r', candidates, '-d', scen / 'counts.xml',
         '-o', scen / 'routes.rou.xml', '--seed', SEED, '--prefix', 'v',
         '--attributes', 'departLane="best" departSpeed="max"', '--mismatch-output', scen / 'mismatch.xml'])


def ml_programs(net, mapping, forecasts, start, column='predicted_count_15m', noise_rng=None, failed=()):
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
            out += actuation_params(failed) + ['  </tlLogic>']
            if k:
                wauts.append(f'    <wautSwitch time="{k * 900}" to="ml_{k}"/>')
        wauts.append('  </WAUT>')
        wauts.append(f'  <wautJunction wautID="w_{tls.getID()}" junctionID="{tls.getID()}"/>')
    return '\n'.join(out + wauts + ['</additional>']), pd.DataFrame(log)


def main():
    forecasts = pd.read_parquet(FORECASTS)
    built = {}
    for fd in INTERSECTIONS:
        net_dir = NET_DIR / fd
        net = build_nets(fd, net_dir)
        mapping, center = map_detectors(net, fd)
        mapping.to_csv(net_dir / 'detector_mapping.csv', index=False)
        counts = load_counts(mapping.detid.tolist())
        fc = forecasts[forecasts.detid.isin(mapping.detid)]
        built[fd] = (net_dir, net, mapping, center, counts, fc, day_windows(counts, fc, mapping))
    days = pick_days({fd: b[-1] for fd, b in built.items()})
    meta = []
    for fd, (net_dir, net, mapping, center, counts, fc, windows) in built.items():
        name, _, scale = INTERSECTIONS[fd]
        scale = float(os.environ.get(f'DEMAND_SCALE_{fd}', scale))
        for label, day in zip(DAYS, days):
            start = windows.start[day]
            scen = SCEN_DIR / fd / label
            scen.mkdir(parents=True, exist_ok=True)
            write_demand(scen, net_dir, counts, mapping, start, scale)
            (scen / 'cameras.add.xml').write_text(cameras_program(net, center))
            runs = [('ml', 'predicted_count_15m', None, ()),
                    ('ml_noise', 'predicted_count_15m', np.random.default_rng(SEED), ()),
                    ('oracle', 'count_target_15m', None, ())]  # oracle: diagnostic only
            for level, lanes in failed_lanes(net, center).items():  # same failed lanes for cameras and ml
                tag = f'f{round(level * 100)}'
                (scen / f'cameras_{tag}.add.xml').write_text(cameras_program(net, center, lanes, f'cameras_{tag}'))
                runs.append((f'ml_{tag}', 'predicted_count_15m', None, lanes))
            for mode, column, rng, lanes in runs:
                xml, log = ml_programs(net, mapping, fc, start, column, rng, lanes)
                (scen / f'{mode}.add.xml').write_text(xml)
                log.to_csv(scen / f'{mode}_plan.csv', index=False)
            meta.append({'id': f'{fd}/{label}', 'intersection': fd, 'name': name, 'center': center, 'day': label,
                         'date': str(day.date()), 'start': str(start), 'scale': scale})
    (SCEN_DIR / 'scenarios.json').write_text(json.dumps(meta, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
