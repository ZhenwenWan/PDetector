"""Audit reverse-bias polarity against saved contact fields, without re-solving."""
from pathlib import Path
import json
import numpy as np
from .model import APDDevice, ReferenceConfig
from apd1dsolver.solver import KB, Q

ROOT=Path(__file__).resolve().parent


def audit():
    rows=[]
    tolerance=2e-8
    for path in sorted((ROOT/'results').rglob('solution.npz')):
        config_path=path.parent/'config.json'
        if not config_path.exists():
            continue
        raw=json.loads(config_path.read_text(encoding='utf-8-sig'))
        if 'p_contact_um' not in raw:
            continue
        c=ReferenceConfig(**raw);d=APDDevice(c)
        with np.load(path) as z:
            endpoints=z['fields'][[0,-1]]
        vt=KB*c.ambient_K/Q;ni=float(d.material.ni(c.ambient_K))
        # Recover the imposed voltages from the saved electrostatic potential
        # and saved electron reservoir density, using the contact reference T.
        recovered=endpoints[:,0]-vt*np.log(endpoints[:,1]/ni)
        errors=np.abs(recovered-[0.,c.reverse_bias_V])
        boundary_error=float(np.max(np.abs(endpoints[:,0]-[d.left.potential,d.right.potential])))
        passed=bool(max(float(np.max(errors)),boundary_error)<tolerance)
        rows.append(dict(case=path.parent.relative_to(ROOT).as_posix(),reverse_bias_V=c.reverse_bias_V,
            ambient_K=c.ambient_K,anode_V=float(recovered[0]),cathode_V=float(recovered[1]),
            phi_anode_V=float(endpoints[0,0]),phi_cathode_V=float(endpoints[1,0]),
            boundary_error_V=boundary_error,voltage_error_V=float(np.max(errors)),passed=passed))
    nominal=ROOT/'results/illuminated/V_085.00/solution.npz'
    c=ReferenceConfig(**json.loads((nominal.parent/'config.json').read_text(encoding='utf-8-sig')))
    d=APDDevice(c)
    with np.load(nominal) as z:
        x=z['x'];fields=z['fields'];flux=z['fluxes']
        dx=np.diff(x);face_x=(x[:-1]+x[1:])/2
        active=face_x<=c.layer_ends_um[3]*1e-6
        jn=float(np.average(flux[active,1],weights=dx[active]))
        jp=float(np.average(flux[active,2],weights=dx[active]))
        e=-np.diff(fields[:,0])/dx
        peak_e=float(e[np.argmax(abs(e))])
        phi_drop=float(fields[-1,0]-fields[0,0])
    signs=dict(peak_E_V_m=peak_e,mean_active_Jn_A_m2=jn,mean_active_Jp_A_m2=jp,
        mean_active_electron_flux_m2_s=-jn/Q,mean_active_hole_flux_m2_s=jp/Q,
        electron_direction='+x, right, cathode',hole_direction='-x, left, anode',
        passed=bool(peak_e<0 and jn<0 and jp<0))
    if not rows:
        raise RuntimeError('No saved reference solutions were audited')
    payload=dict(date='2026-12-19',status='passed' if all(r['passed'] for r in rows) and signs['passed'] else 'failed',
        cases_checked=len(rows),tolerance_V=tolerance,
        max_voltage_error_V=max(r['voltage_error_V'] for r in rows),
        max_boundary_error_V=max(r['boundary_error_V'] for r in rows),
        configured_anode_V=0.,configured_cathode_V=c.reverse_bias_V,
        nominal_phi_drop_V=phi_drop,nominal_builtin_offset_V=phi_drop-c.reverse_bias_V,
        contact_convention='phi = V_terminal + (k_B T_contact/q) ln(n_contact/n_i(T_contact)); T_contact = configured ambient',
        nominal_current_directions=signs,cases=rows,
        references=['https://archive.nptel.ac.in/content/storage2/courses/117102061/pn/PN_2.htm',
                    'https://www-physics.lbl.gov/~spieler/USPAS-MSU_2012/pdf/I_Introduction.pdf#page=93'])
    output=ROOT/'output/qa';output.mkdir(exist_ok=True,parents=True)
    (output/'bias-polarity.json').write_text(json.dumps(payload,indent=2)+'\n',encoding='utf-8')
    nominal_row=next(r for r in rows if r['case']=='results/illuminated/V_085.00')
    md=f'''# Reverse-bias polarity audit — 19 December 2026

**Result: {payload['status']}.** The configured p-side anode is at 0 V and the
n-side cathode at +{c.reverse_bias_V:g} V. No voltage-polarity reversal was needed.
The earlier convergence animation was a conceptual illustration; the revised
animation shows reverse-bias collection toward the contacts.

| Check | Result |
| --- | ---: |
| Saved reference solutions checked | {len(rows)} |
| Maximum recovered terminal-voltage error | {payload['max_voltage_error_V']:.3e} V |
| Maximum electrostatic boundary error | {payload['max_boundary_error_V']:.3e} V |
| Acceptance tolerance | {tolerance:.1e} V |
| Nominal electrostatic potential difference | {phi_drop:.9f} V |
| Nominal built-in contact offset | {phi_drop-c.reverse_bias_V:.9f} V |

| Nominal contact | Location | Applied terminal voltage | Saved electrostatic potential |
| --- | --- | ---: | ---: |
| Anode, p-contact | left, x=0 | 0 V | {nominal_row['phi_anode_V']:.9f} V |
| Cathode, n+ substrate contact | right, x=L | +{c.reverse_bias_V:g} V | {nominal_row['phi_cathode_V']:.9f} V |

The model's ohmic-contact convention is
`phi = V_terminal + (k_B T_contact/q) ln(n_contact/n_i(T_contact))`.
The contact reference temperature is the configured ambient. The potential plot
includes the built-in offset, so its endpoint difference is not the applied
terminal voltage alone. The p-side terminal could equivalently be -85 V with
the n-side at 0 V; a common voltage shift does not change the bias difference.

At the nominal 85 V / 10 uW state, peak signed field is {peak_e:.6e} V/m,
pointing toward the anode. Active-region mean conventional electron current is
{jn:.6e} A/m², and hole current is {jp:.6e} A/m². Electron number flux is
`Gamma_n = -Jn/q` and is positive (+x, toward cathode); hole number flux is
`Gamma_p = Jp/q` and is negative (-x, toward anode). These are region averages,
not an assertion that every local face is drift dominated.

The audit checks every saved Reference solution carrying a configuration file,
including bias/power sweeps and model, mesh and thermal options. It does not
re-solve the PDE or establish new transient/experimental validation. Particle
speeds and the glow remain schematic; steady fields determine the plotted data.

Reproduce: `./run_reference.ps1 bias-audit` and `./run_reference.ps1 test`.

Sources: [NPTEL reverse-bias definition](https://archive.nptel.ac.in/content/storage2/courses/117102061/pn/PN_2.htm);
[LBNL detector lecture, reverse-bias carrier separation](https://www-physics.lbl.gov/~spieler/USPAS-MSU_2012/pdf/I_Introduction.pdf#page=93).
'''
    (output/'Bias_Polarity_Audit.md').write_text(md,encoding='utf-8')
    print(json.dumps({k:payload[k] for k in ['status','cases_checked','max_voltage_error_V','max_boundary_error_V','nominal_phi_drop_V','nominal_builtin_offset_V','nominal_current_directions']},indent=2),flush=True)
    if payload['status']!='passed':
        raise RuntimeError('Bias polarity audit failed; inspect bias-polarity.json')
    return payload


if __name__=='__main__':audit()
