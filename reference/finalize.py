"""Record verifiable delivery hashes and QA outcomes; no solver reruns."""
from pathlib import Path
import json
import hashlib


def finalize():
    root=Path(__file__).resolve().parent
    output=root/'output'
    physics=json.loads((root/'results/validation.json').read_text(encoding='utf-8-sig'))
    qa=json.loads((output/'qa/animation-map.json').read_text(encoding='utf-8-sig'))
    video=json.loads((output/'qa/video-metadata.json').read_text(encoding='utf-8-sig'))
    check=json.loads((output/'qa/layout-contrast.json').read_text(encoding='utf-8-sig'))
    bias=json.loads((output/'qa/bias-polarity.json').read_text(encoding='utf-8-sig'))
    tests=json.loads((output/'qa/tests.json').read_text(encoding='utf-8-sig'))
    particles=qa.get('particle_checks', {})
    iv_bands=qa.get('iv_band_checks', {})
    iv_band_passed=all(iv_bands.get(k,False) for k in ['iv_anchors_match','curve_grows','complete_baseline','fixed_power_trace_preserved','separate_power_track','marker_in_axes','old_panel_removed','device_enlarged','bands_distinct','valence_not_free_drift'])
    particle_passed=all(particles.get(k,False) for k in ['directions','opposite_motion','higher_current_more_packets','deterministic_seek','labels_above_stack','collect_to_contacts','terminal_polarity','source_driven_glow','dynamic_transition_glow','chinese_captions'])
    if not (physics['status']=='passed' and bias['status']=='passed' and tests['status']=='passed' and not qa['failures'] and qa['replay_checks']['passed'] and check['ok'] and particle_passed and iv_band_passed):
        raise RuntimeError('Delivery QA incomplete')
    stream=video['streams'][0]
    if (stream['width'],stream['height'],stream['nb_frames'],video['format']['duration'])!=(1920,1080,'1920','64.000000'):
        raise RuntimeError('Unexpected video dimensions, duration or frame count')
    paths=[output/'video/Reference_APD.mp4',output/'video/Reference_APD_Carriers.mp4',output/'video/Reference_APD_Convergence_ZH.mp4',output/'video/Reference_APD_ReverseBias_ZH.mp4',output/'video/Reference_APD_IV_Bands_ZH.mp4',output/'pdf/Reference_APD_Validation.pdf',output/'Interactive_Replay.html',
        output/'Poster.png',root/'reference_config.json',root/'sources.json',root/'README.md',root/'results/validation.json',
        root/'results/checks.csv',root/'results/sweep.csv',root/'animation/assets/steady-data.js',root/'animation/index.html',
        output/'qa/animation-map.json',output/'qa/layout-contrast.json',output/'qa/tests.json',output/'qa/video-metadata.json',output/'qa/bias-polarity.json',output/'qa/Bias_Polarity_Audit.md',
        *root.glob('*.py'),root/'animation/build.py',root/'animation/composition.html.template',root/'animation/player.js',
        root/'animation/qa.mjs',root/'animation/REVIEW.md',root/'animation/data-manifest.json',root/'animation/assets/gsap.min.js',*root.glob('animation/assets/*.ttf'),*root.glob('animation/assets/*.ttc'),
        *root.glob('*.ps1'),*output.glob('figures/*.png'),*output.glob('figures/*.svg'),
        root.parent/'apd1dsolver/solver.py',root.parent/'run_reference.ps1',root.parent/'SUBTASKS.md']
    payload=dict(subtask='Reference',status='complete',date='2026-12-19',
        final_project_folder=r'C:\Users\aw4wz\Documents\Codex\APD',
        checks_passed=sum(c['passed'] for c in physics['checks']),checks_total=len(physics['checks']),tests_passed=tests['tests'],
        reverse_bias_audit=dict(cases_checked=bias['cases_checked'],max_voltage_error_V=bias['max_voltage_error_V'],status=bias['status']),
        animation=dict(duration_s=64,width=1920,height=1080,fps=30,frames=1920,codec='h264',physical_time=False,
            checked_steady_anchors=qa['anchor_checks'],max_anchor_error=qa['max_anchor_error'],
            runtime_errors=0,layout_errors=0,contrast_passed=check['contrast']['passed'],
            contrast_checked=check['contrast']['checked'],interactive_controls_passed=True,
            carrier_motion_checks_passed=particle_passed,carrier_motion='reverse-bias collection: white holes to anode; large red conduction electrons to cathode; small red valence occupancy markers',
            iv_and_band_checks_passed=iv_band_passed,iv_max_anchor_error=iv_bands['max_anchor_error'],device_size_px=iv_bands['device_size_px'],caption_language='zh-CN',render_cli='0.10.46'),
        limitations=['Synthetic reference, not experimentally calibrated','Local-field avalanche and reduced steady energy closure',
                     'No transient or Geiger avalanche claim','Sub-floor dark current unresolved'],
        artifacts=[dict(path=str(p.relative_to(root.parent)).replace('\\','/'),bytes=p.stat().st_size,
            sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in paths])
    (output/'delivery_manifest.json').write_text(json.dumps(payload,indent=2)+'\n')
    print(json.dumps({k:payload[k] for k in ['status','checks_passed','tests_passed','animation']},indent=2))
    return payload


if __name__=='__main__':finalize()
