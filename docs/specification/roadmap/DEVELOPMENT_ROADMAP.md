# NEXUS ACCESS — Development Roadmap

**Version:** 1.0 — proposed plan  
**Strategy:** documentation first, then incremental implementation on feature branches.

## Phase 0 — Specification and repository baseline
- Add and review the NEXUS ACCESS specification documents.
- Audit current source against README claims.
- Run the existing test suite and record baseline.
- Identify duplicate/overlapping services and undocumented contracts.
- Agree on support policy for Python and each operating system.

**Exit criteria:** reviewed requirements, architecture decisions and reproducible test baseline.

## Phase 1 — Adaptive Core
- Define versioned capability and profile schemas.
- Implement CapabilityRegistry.
- Implement deterministic AdaptiveEngine rules.
- Integrate existing UserProfiles and ContextProfiles.
- Add permission/risk checks, preview and rollback.
- Add unit and integration tests.

**Exit criteria:** profile changes are validated, user-controlled, reversible and do not enable unavailable capabilities.

## Phase 2 — Universal Interaction
- Stabilize input arbitration and shared action contract.
- Improve keyboard, switch, gaze and voice interoperability.
- Add graceful degradation and input status.
- Validate emergency stop and cancellation behavior.

**Exit criteria:** failure of one input channel does not disable independent channels.

## Phase 3 — Application Accessibility
- Normalize accessibility-tree inspection.
- Improve app discovery and control.
- Add focus navigation and safe alternative actions.
- Label OCR results as fallback/uncertain.
- Test representative native and web applications.

**Exit criteria:** supported operations and limitations are documented per platform/application.

## Phase 4 — Sensory and Cognitive Support
- Notification manager and persistent alerts.
- Captions/visual alerts where supported.
- Reduced motion, focus mode and simplified workflows.
- Document reading and typing assistance improvements.

**Exit criteria:** core NEXUS UI is validated with relevant assistive technologies.

## Phase 5 — System and Security
- Accessible authentication guidance and credential-manager interoperability research.
- Public/shared computer mode.
- Permission inventory and privacy controls.
- Enterprise/VDI compatibility investigation.
- Recovery/pre-boot feasibility study.

**Exit criteria:** no security bypass; clear permission and compatibility reporting.

## Phase 6 — Cross-platform validation
- Windows validation.
- macOS validation.
- Linux validation across selected desktop environments.
- Packaging and dependency extras.
- Offline installation/resource management.

**Exit criteria:** each advertised platform has documented test evidence.

## Phase 7 — User validation and release candidate
- Co-design sessions with disabled users.
- Resolve high-severity usability blockers.
- Documentation, accessible onboarding and support.
- Release notes and known limitations.
- Re-run full automated and manual test plan.

**Exit criteria:** evidence-based release readiness review.

## Implementation rules

- Do not rewrite working modules without a demonstrated reason.
- Add features behind capability checks and optional dependencies.
- Keep changes small and independently testable.
- Every phase uses a feature branch and pull request.
- Do not merge based only on a green unit-test suite; manual accessibility validation is also required.
