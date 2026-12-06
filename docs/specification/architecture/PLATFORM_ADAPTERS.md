# NEXUS ACCESS — Platform Adapter Strategy

**Version:** 1.0 — proposed design

## 1. Purpose

Provide a common NEXUS capability interface while isolating OS-specific APIs, permissions, dependencies and behavior.

## 2. Adapter contract

Each adapter should expose:
- platform and version metadata;
- capability discovery;
- permission state and permission request guidance;
- normalized accessibility-tree operations where supported;
- supported action operations;
- health and diagnostic information;
- clear unsupported/degraded results.

Adapters must not return success for an operation that was not completed or verified. Avoid importing platform-specific packages from shared core modules.

## 3. Windows

Potential integration areas:
- Microsoft UI Automation for accessible element trees and patterns.
- Native accessibility and input settings where documented APIs permit.
- Interoperability with Narrator and third-party readers such as NVDA.
- Device and notification status.
- OS permission boundaries and elevation requirements.

Constraints:
- UIA exposure varies by application.
- Secure desktop/UAC and elevated applications have security boundaries.
- Some global input hooks require permissions and may conflict with other software.
- Do not claim that every application can be controlled.

Official reference: https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-uiautomationoverview

## 4. macOS

Potential integration areas:
- Accessibility API / AX element tree.
- VoiceOver and Voice Control interoperability.
- System accessibility preferences where supported.
- Permission state and user-guided TCC authorization.
- Braille and hearing-related native integrations.

Constraints:
- Accessibility permission is user-controlled.
- API access and automation behavior vary by OS version and app.
- Do not attempt to circumvent TCC or other security controls.

Official reference: https://developer.apple.com/documentation/accessibility/accessibility-api

## 5. Linux

Potential integration areas:
- AT-SPI accessibility bus.
- Orca interoperability.
- Desktop environment and session detection.
- Keyboard, switch and notification integration.
- Optional X11/Wayland-specific input adapters.

Constraints:
- Behavior varies by desktop environment, compositor, toolkit and session type.
- Wayland security model may restrict global input capture/injection.
- Native dependencies may be absent; report missing dependencies clearly.

References:
- https://gnome.pages.gitlab.gnome.org/at-spi2-core/
- https://wiki.gnome.org/Projects/Orca

## 6. Cross-platform capability matrix

| Capability | Windows | macOS | Linux |
|---|---|---|---|
| Accessible UI tree | UIA | AX API | AT-SPI |
| Existing screen reader | Narrator/NVDA/JAWS | VoiceOver | Orca |
| Voice | Native + optional NEXUS | Native + optional NEXUS | Optional NEXUS/native tools |
| Eye/gaze | Hardware/app dependent | Hardware/app dependent | Hardware/app dependent |
| Switch | Native/device dependent + NEXUS | Native/device dependent + NEXUS | Desktop/device dependent + NEXUS |
| OCR | Local engine | Local engine | Local engine |
| Braille | Reader/device dependent | VoiceOver/device dependent | BRLTTY/Orca/device dependent |
| Global input | Permission/API dependent | Permission/API dependent | X11/Wayland dependent |

This matrix is a planning guide, not a compatibility certification.

## 7. Validation policy

Every supported OS release must have a recorded test environment:
- OS version/build;
- desktop environment/session where relevant;
- accessibility services and reader versions;
- device model and connection;
- granted permissions;
- supported and unsupported operations;
- test date and result.

A feature must be marked `not_tested` until verified on a real environment.
