#!/usr/bin/env python3
"""Named offline selection regression failures using the existing Docker harness."""
import importlib.util
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('selection_mutations',ROOT/'conformance/observationmatch/mutate.py')
harness=importlib.util.module_from_spec(spec);spec.loader.exec_module(harness)
CORE='internal/aprime/application/observationselection/service.go'
TEST='TestSelectionRechecksLockedSnapshot/'
harness.MUTANTS=[
 ('locked-verification',CORE,'current, err := s.evaluate(ctx, p.expected, locked)','current, err := p.binding, error(nil)',TEST+'signature','changed locked selection recorded: signature'),
 ('CAS-versions',CORE,'c != snapshot.Conditions','false && c != snapshot.Conditions',TEST+'state-version','changed locked selection recorded: state-version'),
 ('coordinator-epoch',CORE,'c != snapshot.Conditions','false && c != snapshot.Conditions',TEST+'fence','changed locked selection recorded: fence'),
 ('frozen-binding',CORE,'current != p.binding','false && current != p.binding',TEST+'round','changed locked selection recorded: round'),
 ('template-pin',CORE,'snapshot.TemplateDigest != e.Work.TemplateDigest','false && snapshot.TemplateDigest != e.Work.TemplateDigest',TEST+'template','changed locked selection recorded: template'),
 ('typed-absence',CORE,'r.DesiredState != "currently_absent" || r.Incarnation != "absent" || r.EffectHistory != "unknown"','false','TestTypedSelectionRequiresActualAbsenceAndOpaqueProposal','present fields became an absence proposal'),
]

if __name__=='__main__':harness.main()
