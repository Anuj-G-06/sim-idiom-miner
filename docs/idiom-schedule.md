# Idiom mining schedule

**Generated 2026-10-05 from [`scripts/build_idiom_schedule.py`](../scripts/build_idiom_schedule.py).** Do not edit by hand.

Windows are **release date ± 1 year**, per the stage-3 decision. Versions and dates come from SIM's verified PEP index and release table, not from transcription.

## Corrections to the supplied table

| PEP | as supplied | verified | title |
|---|---|---|---|
| 604 | `3.1` | **`3.10`** | Allow writing union types as ``X \| Y`` |
| 612 | `3.1` | **`3.10`** | Parameter Specification Variables |
| 613 | `3.1` | **`3.10`** | Explicit Type Aliases |
| 647 | `3.1` | **`3.10`** | User-Defined Type Guards |

All four look like the same paste truncation (`3.10` → `3.1`).


## Wave 1 — the first five

| PEP | title | ver | released | window | SIM detector | pairable |
|---|---|---|---|---|---|---|
| **484** | Type Hints | 3.5 | 2015-09-13 | 2014-09-13 → 2016-09-13 | annotation-resolvability | yes |
| **526** | Syntax for Variable Annotations | 3.6 | 2016-12-23 | 2015-12-23 → 2017-12-23 | variable-annotations | no |
| **604** | Allow writing union types as ``X \| Y`` | 3.10 | 2021-10-04 | 2020-10-04 → 2022-10-04 | union-syntax | **yes** |
| **673** | Self Type | 3.11 | 2022-10-24 | 2021-10-24 → 2023-10-24 | — | unknown |
| **695** | Type Parameter Syntax | 3.12 | 2023-10-02 | 2022-10-02 → 2024-10-02 | — | unknown |

## Scheduled, not yet started

| PEP | title | ver | released | window | SIM detector | pairable |
|---|---|---|---|---|---|---|
| **560** | Core support for typing module and generic t | 3.7 | 2018-06-27 | 2017-06-27 → 2019-06-27 | — | unknown |
| **561** | Distributing and Packaging Type Information | 3.7 | 2018-06-27 | 2017-06-27 → 2019-06-27 | — | unknown |
| **544** | Protocols: Structural subtyping (static duck | 3.8 | 2019-10-14 | 2018-10-14 → 2020-10-14 | protocol, runtime-checkable-protocol | no |
| **589** | TypedDict: Type Hints for Dictionaries with  | 3.8 | 2019-10-14 | 2018-10-14 → 2020-10-14 | typed-dict | no |
| **591** | Adding a final qualifier to typing | 3.8 | 2019-10-14 | 2018-10-14 → 2020-10-14 | — | unknown |
| **593** | Flexible function and variable annotations | 3.9 | 2020-10-05 | 2019-10-05 → 2021-10-05 | — | unknown |
| **612** | Parameter Specification Variables | 3.10 | 2021-10-04 | 2020-10-04 → 2022-10-04 | — | unknown |
| **613** | Explicit Type Aliases | 3.10 | 2021-10-04 | 2020-10-04 → 2022-10-04 | — | unknown |
| **647** | User-Defined Type Guards | 3.10 | 2021-10-04 | 2020-10-04 → 2022-10-04 | — | unknown |
| **646** | Variadic Generics | 3.11 | 2022-10-24 | 2021-10-24 → 2023-10-24 | — | unknown |
| **655** | Marking individual TypedDict items as requir | 3.11 | 2022-10-24 | 2021-10-24 → 2023-10-24 | — | unknown |
| **675** | Arbitrary Literal String Type | 3.11 | 2022-10-24 | 2021-10-24 → 2023-10-24 | — | unknown |
| **681** | Data Class Transforms | 3.11 | 2022-10-24 | 2021-10-24 → 2023-10-24 | — | unknown |
| **688** | Making the buffer protocol accessible in Pyt | 3.12 | 2023-10-02 | 2022-10-02 → 2024-10-02 | — | unknown |
| **692** | Using TypedDict for more precise \*\*kwargs  | 3.12 | 2023-10-02 | 2022-10-02 → 2024-10-02 | — | unknown |
| **698** | Override Decorator for Static Typing | 3.12 | 2023-10-02 | 2022-10-02 → 2024-10-02 | — | unknown |
| **696** | Type Defaults for Type Parameters | 3.13 | 2024-10-07 | 2023-10-07 → 2025-10-07 | — | unknown |
| **702** | Marking deprecations using the type system | 3.13 | 2024-10-07 | 2023-10-07 → 2025-10-07 | — | unknown |
| **705** | TypedDict: Read-only items | 3.13 | 2024-10-07 | 2023-10-07 → 2025-10-07 | — | unknown |
| **742** | Narrowing types with TypeIs | 3.13 | 2024-10-07 | 2023-10-07 → 2025-10-07 | — | unknown |
| **749** | Implementing PEP 649 | 3.14 | 2025-10-07 | 2024-10-07 → 2026-10-07 ⚠ incomplete | — | unknown |
| **8** | Style Guide for Python Code | — | — | — | 15 idioms (style) | yes |

## Proposed additions (not in the supplied table)

| PEP | title | ver | released | window | SIM detector | pairable |
|---|---|---|---|---|---|---|
| **3107** | Function Annotations | 3.0 | 2008-12-03 | 2007-12-03 → 2009-12-03 | — | unknown |
| **563** | Postponed Evaluation of Annotations | 3.7 | 2018-06-27 | 2017-06-27 → 2019-06-27 | — | unknown |
| **586** | Literal Types | 3.8 | 2019-10-14 | 2018-10-14 → 2020-10-14 | — | unknown |
| **585** | Type Hinting Generics In Standard Collection | 3.9 | 2020-10-05 | 2019-10-05 → 2021-10-05 | builtin-generics, abc-imports | yes |
| **649** | Deferred Evaluation Of Annotations Using Des | 3.14 | 2025-10-07 | 2024-10-07 → 2026-10-07 ⚠ incomplete | — | unknown |

- **PEP 563** — `from __future__ import annotations` - the anticipation mechanism itself. Status is Superseded (by PEP 649), which makes it a rare case of an idiom that was standard and then un-recommended

- **PEP 585** — the most-used typing modernisation of all (List[int] -> list[int]); SIM already detects it

- **PEP 586** — Literal types; completes the 3.8 typing cohort

- **PEP 649** — your table lists PEP 749 (which implements it) but not 649 itself

- **PEP 3107** — function annotations, Python 3.0 (2008) - the origin of the whole line. Needed for any long-run trend

---

## Why `pairable` matters more than it looks

An adoption **rate** needs a denominator. For most typing PEPs there is no legacy
counterpart to count against — there was no prior way to write `Self` or a `TypedDict`.
Those idioms can only be reported as a **usage count over potential-use sites**
(Dyer ICSE 2014), never as a percentage of a legacy form.

`pairable` marks the ones where SIM can currently compute a genuine rate. Of the supplied
table, that is a small minority — which is a finding about the idiom set, and it decides
what the headline chart can even say.

