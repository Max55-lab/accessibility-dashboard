# NEXUS ACCESS — System Architecture

**Version:** 1.0 — proposed target architecture

## 1. Architectural principles

1. Keep the existing modular bridge design and evolve it rather than rewrite it.
2. Keep the core framework-agnostic; Qt belongs in the presentation layer.
3. Modules communicate through the EventBus and documented service contracts.
4. OS-specific code lives behind platform adapters.
5. One shared ActionExecutor remains the controlled path for NEXUS-generated actions.
6. A module failure must be isolated and reported.
7. Local/offline operation is the default.
8. User approval, permission checks, auditability and rollback are cross-cutting concerns.

## 2. Logical layers

### Presentation
Simple Mode, Advanced Mode, onboarding, settings, diagnostics, status and help. UI controls must expose semantic names/states and support keyboard navigation.

### Application services
Adaptive Engine, profile services, capability registry, notification manager, diagnostics, localization and document services.

### Coordination core
EventBus, ModuleManager, ModuleBase contract, ActionExecutor, ActionHistory, InputArbitrator, SafetyGuard and PrivacyManager.

### Feature modules
Voice, eye/gaze, switch, screen reader bridge, app discovery/control, OCR, typing assistance, captions, braille and hardware adapters.

### Platform adapters
Windows UI Automation and OS integrations; macOS Accessibility API and system integrations; Linux AT-SPI and desktop-environment integrations.

### Local resources
Configuration, profiles, dictionaries, speech/OCR models, audit records and optional routine definitions.

## 3. Target flow

```mermaid
flowchart TB
  USER[User] --> UI[Simple / Advanced UI]
  UI --> APP[Application Services]
  APP --> ADAPT[Adaptive Engine]
  APP --> PROFILE[Profile Services]
  APP --> DIAG[Diagnostics]
  ADAPT --> CAP[Capability Registry]
  ADAPT --> BUS[EventBus]
  PROFILE --> BUS
  BUS --> MOD[Feature Modules]
  MOD --> INPUT[Input Arbitrator]
  INPUT --> SAFE[Safety and Permission Checks]
  SAFE --> EXEC[Shared ActionExecutor]
  EXEC --> HIST[Action History / Audit]
  MOD --> OS[Platform Adapter Interfaces]
  OS --> WIN[Windows]
  OS --> MAC[macOS]
  OS --> LIN[Linux]
  PRIV[Privacy / Offline Services] --> APP
```

## 4. Component contracts

- **ModuleBase:** lifecycle, configuration, health and capability declaration.
- **ModuleManager:** discovery, dependency checks, start/stop and fault isolation.
- **EventBus:** typed/documented topics; payload schemas and thread ownership must be explicit.
- **CapabilityRegistry:** reports available, unavailable, permission-blocked, degraded and unverified capabilities.
- **AdaptiveEngine:** evaluates user-approved rules and emits proposed configuration changes.
- **ActionExecutor:** validates and executes approved actions; no module should bypass it for system-level input injection.
- **SafetyGuard:** validates risk, confirmation and emergency-stop state.
- **PrivacyManager:** consent, visible indicators, retention and deletion.
- **Platform adapter:** exposes normalized operations and capability metadata without leaking OS-specific types into feature modules.

## 5. Event and action model

Every action request should include:
- unique action ID;
- source module/input channel;
- target application/window when available;
- normalized action type and arguments;
- confidence/uncertainty where relevant;
- permission/safety classification;
- cancellation/timeout policy.

The executor should return a structured result: success, rejected, unsupported, permission denied, timed out or failed. Do not represent an attempted action as successful until the platform confirms it where confirmation is available.

## 6. Failure isolation

- Optional module crash: stop that module, publish health/error event, preserve other modules.
- Camera/microphone unavailable: disable dependent feature and show alternative input choices.
- Platform API unavailable: mark capability unsupported or permission-blocked; do not silently fall back to unsafe automation.
- Event backlog: apply bounded queues/backpressure and expose degraded health.
- Configuration invalid: validate and preserve last-known-good settings.

## 7. Data and configuration

Use versioned schemas for user profiles, context profiles, module configuration and capability declarations. Migrations must be explicit and reversible where practical. Avoid storing secrets in JSON configuration. Keep generated models/resources separate from user settings.

## 8. Packaging and dependencies

Keep optional dependencies optional. Declare platform extras and module extras rather than forcing every user to install camera, OCR, speech and OS integration dependencies. Pin/test supported dependency ranges and document native prerequisites.

## 9. Architecture decisions to record

Create ADRs before:
- changing EventBus threading semantics;
- moving or renaming existing modules;
- changing the action execution/security boundary;
- selecting a new speech/OCR engine;
- adding cloud synchronization;
- introducing a plugin trust/signature model.
