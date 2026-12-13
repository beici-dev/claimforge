# SPDX-License-Identifier: Apache-2.0
"""claimforge: compile a paper from a spec and a manifest, or refuse to.

The organising claim is that a paper is a *compilation*: every sentence that reports a number is a
slot bound to a file, and the build fails when a number has no source. This package implements the
binding, the number audit, the claim audit and the renderer.
"""

__version__ = "1.2.1"
