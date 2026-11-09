#!/usr/bin/env python3
"""Run the real build/API qualification plus independent live network controls.

Only a fresh owned stand is accepted. This wrapper reuses the mandatory source
pins/cleanup from the runtime runner and adds actual denied/healthy/removal flows;
it does not interpret an unavailable endpoint or CNI readiness as isolation.
"""
import importlib.util
from pathlib import Path


def load(name):
    spec = importlib.util.spec_from_file_location('jenkins_network_runner_'+name, Path(__file__).with_name(name+'.py'))
    module = importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


runtime, network = load('check_runtime'), load('network')
build_qualification = runtime.qualify


def qualify(stand, report):
    build_qualification(stand, report)
    report['stage'] = 'live-network-controls'
    network.qualify(stand, report)


if __name__ == '__main__':
    runtime.qualify = qualify
    raise SystemExit(runtime.main())
