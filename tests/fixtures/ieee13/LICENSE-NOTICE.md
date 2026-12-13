# Third-party notice — IEEE 13 Node Test Feeder

The IEEE 13 Node Test Feeder model vendored in this directory
(`IEEE13Nodeckt.dss`, `IEEE13Node_BusXY.csv`, `IEEELineCodes.DSS`) is
third-party code, committed byte-identical to upstream and **not** covered by
this repository's MIT `LICENSE`. It is redistributed under its original
BSD-3-Clause licence, which is MIT-compatible provided the copyright notice,
licence text, and disclaimer below are retained — they are, verbatim.

- Source files: `Version8/Distrib/IEEETestCases/13Bus/IEEE13Nodeckt.dss` and
  `Version8/Distrib/IEEETestCases/13Bus/IEEE13Node_BusXY.csv`
- Line-code data: `Version8/Distrib/IEEETestCases/IEEELineCodes.DSS` (the
  13Bus subdirectory's own `IEEELineCodes.DSS` contains only
  `redirect ../IEEELineCodes.DSS`, so the parent-directory file is vendored
  directly, flattening the redirect)
- Licence text: `License.txt` in the same repository
- Upstream: <https://github.com/dss-extensions/electricdss-tst>
- Fetched: 2026-09-06

`Master.dss` (one line, `Redirect IEEE13Nodeckt.dss`) and `study.yaml` (the
dss-grid-side screening bounds) are this repository's own files.

## Upstream licence (`License.txt`, reproduced verbatim)

```text
* Copyright (c) 2018-2024, DSS-Extensions contributors
* Copyright (c) 2008-2024, Electric Power Research Institute, Inc.
* All rights reserved.
*
* Redistribution and use in source and binary forms, with or without
* modification, are permitted provided that the following conditions are met:
*     * Redistributions of source code must retain the above copyright
*       notice, this list of conditions and the following disclaimer.
*     * Redistributions in binary form must reproduce the above copyright
*       notice, this list of conditions and the following disclaimer in the
*       documentation and/or other materials provided with the distribution.
*     * Neither the name of the Electric Power Research Institute, Inc., nor
*       the names of its contributors may be used to endorse or promote
*       products derived from this software without specific prior written
*       permission.
*
* THIS SOFTWARE IS PROVIDED BY Electric Power Research Institute, Inc., "AS IS"
* AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
* IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
* DISCLAIMED. IN NO EVENT SHALL Electric Power Research Institute, Inc., OR ANY OTHER
* ENTITY CONTRIBUTING TO OR INVOLVED IN THE PROVISION OF THE SOFTWARE, BE
* LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
* CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
* SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
* INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
* CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
* ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
* POSSIBILITY OF SUCH DAMAGE.
```
