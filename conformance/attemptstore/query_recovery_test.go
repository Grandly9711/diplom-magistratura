package attemptstore_test

import (
	"testing"

	contracts "pipeline-tool/conformance/attemptstore"
)

// TestReferenceModelSatisfiesQueryRecoveryContract runs the read contract against
// reopened wrappers over shared model records. It tests the suite's oracles, not
// an installed database, real process recovery, authorization or a lease clock.
func TestReferenceModelSatisfiesQueryRecoveryContract(t *testing.T) {
	contracts.RunQueryRecovery(t, recoveryModelFixture)
}
