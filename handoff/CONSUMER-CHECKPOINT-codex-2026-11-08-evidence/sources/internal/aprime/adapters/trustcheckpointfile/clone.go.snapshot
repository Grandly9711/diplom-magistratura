package trustcheckpointfile

import (
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	"slices"
)

func cloneHead(h current.Head) current.Head {
	h.OutcomeEnvelope = slices.Clone(h.OutcomeEnvelope)
	h.WitnessEnvelope = slices.Clone(h.WitnessEnvelope)
	return h
}
