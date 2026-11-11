package executorcodec

import "pipeline-tool/internal/aprime/application/executor"

// ValidateCreateProfile selects only an explicit frozen-body version. The
// caller must bind the version to verified retained context, never body shape.
// Validation grants no platform authority; unknown/empty versions never fall
// back to v1, and callers must separately enforce their supported dispatch mode.
func ValidateCreateProfile(profile string, w executor.Wire) error {
	switch profile {
	case executor.TemplateBytesV1:
		return ValidateCreate(w)
	case executor.TemplateBytesV2:
		return ValidateCreateV2(w)
	default:
		return ErrBody
	}
}
