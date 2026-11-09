//go:build !linux

package platformqualification

import q "pipeline-tool/internal/aprime/application/platformqualification"

// read refuses unsupported file-safety semantics outside the tested Linux profile.
func read(string, int) ([]byte, error) { return nil, q.ErrConfiguration }
