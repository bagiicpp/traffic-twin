"""Run every scenario x mode in SUMO and export replay data for simulation/web.

Modes (policy in code), all on the fixed-time net, only the centre signal changes: vanilla (fixed-time),
cameras (actuated), ml (actuated, max greens planned from forecasts), ml_noise (forecasts with +-30 % noise)
and oracle (planned from measured counts); the last two are metrics only.
Run after build.py:  uv run python simulation/run.py
"""
import json
import os
from concurrent.futures import ThreadPoolExecutor
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pandas as pd
import sumolib

from build import NET_DIR, SCEN_DIR, SEED, SUMO_BIN, WINDOW, run

ROOT = Path(__file__).resolve().parent
WEB_DATA = ROOT / 'web' / 'data'
POLICIES = {  # mode -> additional loaded on top of the fixed-time net (last loaded program is active)
    'vanilla': None,
    'cameras': 'cameras.add.xml',
    'ml': 'ml.add.xml',
    'ml_noise': 'ml_noise.add.xml',
    'oracle': 'oracle.add.xml',  # diagnostic: plan from measured counts
    # sensitivity test: 20 % / 40 % of the centre's detectors fail as permanent calls (same lanes in both)
    'cameras_f20': 'cameras_f20.add.xml', 'ml_f20': 'ml_f20.add.xml',
    'cameras_f40': 'cameras_f40.add.xml', 'ml_f40': 'ml_f40.add.xml',
}
DIAGNOSTIC = ('oracle',)
REPLAY = ('vanilla', 'cameras', 'ml')
METRIC_STEP = 10  # seconds between points of the live counters
REPEATS = (1, 2, 3, 4, 5)  # extra seeds: single runs near the jam threshold are noisy


def simulate(scen, policy, seed=SEED, replay=True):
    add, net_file = POLICIES[policy], NET_DIR / scen.parent.name / 'static.net.xml'
    out = scen / 'out' / (policy if replay else f'{policy}_seed{seed}')
    out.mkdir(parents=True, exist_ok=True)
    tls_events = out / 'tls_events.add.xml'
    net = sumolib.net.readNet(net_file)
    tls_events.write_text('<additional>\n' + '\n'.join(
        f'  <timedEvent type="SaveTLSSwitchStates" source="{t.getID()}" dest="tls.xml"/>'
        for t in net.getTrafficLights()) + '\n</additional>')
    adds = ','.join(str(p) for p in [scen / add if add else None, tls_events] if p)
    cmd = [SUMO_BIN / 'sumo', '-n', net_file, '-r', scen / 'routes.rou.xml', '-a', adds,
           '--seed', seed, '--end', int((WINDOW.total_seconds()) + 3600), '--time-to-teleport', 300,
           '--tripinfo-output', out / 'tripinfo.xml', '--tripinfo-output.write-unfinished',
           '--tripinfo-output.write-undeparted', '--statistic-output', out / 'stats.xml',
           '--no-step-log', '--no-warnings', '--duration-log.statistics']
    if replay and policy in REPLAY:
        cmd += ['--fcd-output', out / 'fcd.xml', '--fcd-output.attributes', 'x,y,angle,speed']
    run(cmd)
    return out


def tripinfo(out):
    rows = [{k: e.get(k) for k in ('id', 'depart', 'arrival', 'duration', 'departDelay', 'waitingTime', 'timeLoss')}
            for e in ET.parse(out / 'tripinfo.xml').getroot().iter('tripinfo')]
    df = pd.DataFrame(rows).apply(pd.to_numeric, errors='coerce')
    df['finished'] = df.arrival.ge(0)
    df['trip_time'] = df.duration + df.departDelay  # includes waiting to enter the network
    return df


def summary(df, out):
    stats = ET.parse(out / 'stats.xml').getroot()
    done = df[df.finished]
    return {'vehicles': int(len(df)), 'unfinished': int((~df.finished).sum()),
            'teleports': int(stats.find('teleports').get('total')),
            'mean_trip_time_s': round(float(done.trip_time.mean()), 1),
            'mean_waiting_s': round(float(done.waitingTime.mean()), 1),
            'mean_time_loss_s': round(float(done.timeLoss.mean()), 1),
            'last_arrival_s': round(float(done.arrival.max()), 0)}


def live_counters(df, n_frames):
    t = np.arange(0, n_frames, METRIC_STEP)
    done = df[df.finished].sort_values('arrival')
    k = np.searchsorted(done.arrival.to_numpy(), t, side='right')
    cum = lambda col: np.concatenate([[0], np.cumsum(done[col].to_numpy())])
    with np.errstate(invalid='ignore', divide='ignore'):
        trip = np.where(k > 0, cum('trip_time')[k] / k, 0)
        wait = np.where(k > 0, cum('waitingTime')[k] / k, 0)
    return {'step': METRIC_STEP, 'arrived': k.tolist(), 'trip': np.round(trip, 1).tolist(),
            'wait': np.round(wait, 1).tolist()}


def export_fcd(out, dest, origin):
    """Binary replay: Uint32 frame offsets, then Uint16 id, Int16 x/y (dm), Uint8 angle, Uint8 speed (0.25 m/s)."""
    ids, frames, recs = {}, [], []
    for step in ET.iterparse(out / 'fcd.xml', events=('end',)):
        el = step[1]
        if el.tag != 'timestep':
            continue
        frames.append(len(recs))
        for v in el:
            vid = ids.setdefault(v.get('id'), len(ids) % 65536)
            recs.append((vid, (float(v.get('x')) - origin[0]) * 10, (float(v.get('y')) - origin[1]) * 10,
                         float(v.get('angle')) / 360 * 256 % 256, min(float(v.get('speed')) * 4, 255)))
        el.clear()
    frames.append(len(recs))
    r = np.array(recs, dtype=np.float64).reshape(-1, 5)
    with open(dest, 'wb') as f:
        f.write(np.array([len(frames) - 1], dtype='<u4').tobytes())
        f.write(np.array(frames, dtype='<u4').tobytes())
        f.write(r[:, 0].astype('<u2').tobytes())
        f.write(np.round(r[:, 1]).astype('<i2').tobytes())
        f.write(np.round(r[:, 2]).astype('<i2').tobytes())
        f.write(r[:, 3].astype('u1').tobytes())
        f.write(r[:, 4].astype('u1').tobytes())
    return len(frames) - 1


def tls_switches(out):
    states = {}
    for e in ET.parse(out / 'tls.xml').getroot().iter('tlsState'):
        states.setdefault(e.get('id'), []).append([float(e.get('time')), e.get('state')])
    return states


def export_net(fd, center):
    net = sumolib.net.readNet(NET_DIR / fd / 'static.net.xml', withInternal=True, withPrograms=True)
    xmin, ymin, xmax, ymax = net.getBoundary()
    rel = lambda pts: [[round(x - xmin, 1), round(y - ymin, 1)] for x, y in pts]
    # j: inside a junction (no markings), t: ends at a signal (stop line)
    lanes = [{'s': rel(l.getShape()), 'w': l.getWidth(), 'j': int(e.getFunction() == 'internal'),
              't': int(e.getFunction() != 'internal' and e.getToNode().getType().startswith('traffic_light'))}
             for e in net.getEdges(withInternal=True) for l in e.getLanes()]
    junctions = [rel(n.getShape()) for n in net.getNodes() if len(n.getShape()) > 2]
    signals = {t.getID(): [[i, *rel([l.getShape()[-1]])[0]] for l, _, i in t.getConnections()]
               for t in net.getTrafficLights()}
    mapping = pd.read_csv(NET_DIR / fd / 'detector_mapping.csv')
    detectors = [[r.detid, round(r.x - xmin, 1), round(r.y - ymin, 1)] for r in mapping.itertuples()]
    cx, cy = np.mean([xy for _, *xy in signals[center]], axis=0).round(1).tolist()  # middle of the centre's stop lines
    (WEB_DATA / fd).mkdir(parents=True, exist_ok=True)
    (WEB_DATA / fd / 'net.json').write_text(json.dumps({'size': [round(xmax - xmin), round(ymax - ymin)], 'lanes': lanes,
                                                        'junctions': junctions, 'signals': signals, 'center': center,
                                                        'centerXY': [cx, cy], 'detectors': detectors}))
    return xmin, ymin


def repeated(scen, policy):
    """Median and range over REPEATS seeds (same vehicles, different driver randomness).
    Median, so one random gridlock run cannot dominate the headline number."""
    runs = []
    for seed in REPEATS:
        out = simulate(scen, policy, seed, replay=False)
        runs.append(summary(tripinfo(out), out))
    return aggregate(runs)


def aggregate(runs):
    col = lambda k: [r[k] for r in runs]
    res = {'runs': len(runs), 'jammed_runs': sum(r['teleports'] > 0.02 * r['vehicles'] for r in runs)}
    for key, name in [('mean_trip_time_s', 'trip'), ('mean_waiting_s', 'wait'), ('last_arrival_s', 'last')]:
        res |= {f'{name}_median': round(float(np.median(col(key))), 1), f'{name}_min': min(col(key)), f'{name}_max': max(col(key))}
    return res


def main():
    scenarios = json.loads((SCEN_DIR / 'scenarios.json').read_text())
    origins = {m['intersection']: export_net(m['intersection'], m['center']) for m in scenarios}
    for meta in scenarios:
        scen, dest, origin = SCEN_DIR / meta['id'], WEB_DATA / meta['id'], origins[meta['intersection']]
        dest.mkdir(parents=True, exist_ok=True)
        meta['summary'], live, tls = {}, {}, {}
        for policy in POLICIES:
            out = simulate(scen, policy)
            df = tripinfo(out)
            meta.setdefault('diagnostic', {})
            (meta['diagnostic'] if policy in DIAGNOSTIC else meta['summary'])[policy] = summary(df, out)
            if policy in REPLAY:
                n = export_fcd(out, dest / f'{policy}.bin', origin)
                live[policy] = live_counters(df, n)
                tls[policy] = tls_switches(out)
        with ThreadPoolExecutor(max_workers=os.cpu_count()) as pool:
            jobs = {p: pool.submit(repeated, scen, p) for p in POLICIES}
        meta['repeated'] = {p: j.result() for p, j in jobs.items()}
        (dest / 'live.json').write_text(json.dumps({'live': live, 'tls': tls}))
        print(meta['id'], json.dumps(meta['summary'], indent=1))
    (WEB_DATA / 'scenarios.json').write_text(json.dumps(scenarios, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
