"""Portable JSON/CSV and a self-contained, inspectable HTML result."""
import csv
import html
import io
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def write_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def svg_figure(fig):
    stream = io.StringIO()
    fig.savefig(stream, format='svg', bbox_inches='tight')
    plt.close(fig)
    return stream.getvalue()[stream.getvalue().index('<svg'):]


def export_curve(curve, output):
    out = Path(output)
    out.mkdir(parents=True, exist_ok=True)
    write_json(out/'result.json', curve)
    write_json(out/'config.json', curve['config'])
    with (out/'iv.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['voltage_V', 'current_A', 'status', 'maximum_residual', 'peak_temperature_K', 'reason'], extrasaction='ignore')
        writer.writeheader()
        writer.writerows(curve['points'])
    for i, p in enumerate(curve.get('profiles', [])):
        if p is None:
            continue
        a = np.column_stack([p[k] for k in ('x_m', 'potential_V', 'electron_m3', 'hole_m3', 'temperature_K')])
        np.savetxt(out/f'profile_{i:03d}.csv', a, delimiter=',', header='x_m,potential_V,electron_m3,hole_m3,temperature_K', comments='')
        np.savetxt(out/f'field_{i:03d}.csv', np.column_stack((p['field_x_m'], p['electric_field_V_m'])), delimiter=',', header='x_m,electric_field_V_m', comments='')
    fig, ax = plt.subplots(figsize=(8, 3.5))
    voltage = [p['voltage_V'] for p in curve['points']]
    current = [abs(p['current_A'])*1e6 if p['current_A'] is not None else np.nan for p in curve['points']]
    ax.plot(voltage, current, 'o-', color='#007c83', label=curve['engine'])
    failed = [p['voltage_V'] for p in curve['points'] if p['status'] == 'nonconverged']
    if failed:
        ax.scatter(failed, [0.]*len(failed), marker='x', color='crimson', s=65, label='nonconverged (no current)')
    ax.set(xlabel='Reverse bias (V)', ylabel='|Terminal current| (uA)', title='Layered APD / steady local avalanche')
    ax.grid(alpha=.2)
    ax.legend()
    plot = svg_figure(fig)
    accepted = [p for p in curve.get('profiles', []) if p is not None]
    if accepted:
        p = accepted[-1]
        fig, axes = plt.subplots(2, 2, figsize=(10, 6))
        x = np.asarray(p['x_m'])*1e6
        axes[0, 0].plot(np.asarray(p['field_x_m'])*1e6, np.asarray(p['electric_field_V_m'])/1e6)
        axes[0, 0].set_ylabel('Electric field (MV/m)')
        axes[0, 1].semilogy(x, p['electron_m3'], label='electrons')
        axes[0, 1].semilogy(x, p['hole_m3'], label='holes')
        axes[0, 1].set_ylabel('Carrier density (m^-3)')
        axes[0, 1].legend()
        axes[1, 0].plot(x, p['potential_V'])
        axes[1, 0].set_ylabel('Potential (V)')
        axes[1, 1].plot(x, p['temperature_K'])
        axes[1, 1].set_ylabel('Lattice temperature (K)')
        for ax in axes.flat:
            ax.set_xlabel('Depth from anode (um)')
            ax.grid(alpha=.2)
        fig.suptitle(f"Depth profiles at {p['voltage_V']:g} V")
        fig.tight_layout()
        plot += svg_figure(fig)
    rows = ''.join('<tr>'+''.join('<td>'+html.escape(str(p.get(k, '')) if p.get(k) is not None else 'unavailable')+'</td>' for k in ('voltage_V', 'current_A', 'status'))+'</tr>' for p in curve['points'])
    page = '<!doctype html><meta charset="utf-8"><title>APD results</title><style>body{font:16px system-ui;max-width:1100px;margin:40px auto;padding:0 20px;color:#183246}svg{max-width:100%;height:auto}td,th{padding:10px;border-bottom:1px solid #ddd;text-align:left}pre{white-space:pre-wrap}</style>'
    page += '<h1>APD simulation results</h1><p>All-InP, steady linear mode. Current sign follows the conventional current in the positive depth direction. Failed points are unavailable.</p>'+plot
    page += '<table><tr><th>Reverse bias (V)</th><th>Signed current (A)</th><th>Status</th></tr>'+rows+'</table><h2>Inputs</h2><pre>'+html.escape(json.dumps(curve['config'], indent=2))+'</pre>'
    (out/'report.html').write_text(page, encoding='utf-8')
    return out/'report.html'
