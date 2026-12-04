# Notices

Timekeeper is MIT-licensed (see LICENSE). It includes work derived from the projects below,
under their own licences.

## Cal.diy

The scheduling engine (`server/studioapps/timekeeper/engine.py`) ports the slot and date-range logic of
Cal.diy's `packages/features/schedules/lib/slots.ts` and `date-ranges.ts` to Python, and
`server/tests/test_engine.py` rewrites its test cases from `slots.test.ts` and
`date-ranges.test.ts`. No other Cal.diy code is used.

Source: https://github.com/calcom/cal.diy

```
MIT License

Copyright (c) 2020-present Cal.com, Inc.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

Cal.diy's README recommends it for personal, non-production use. That advice is about Cal.diy as
a whole; Timekeeper uses only the ported logic above, covered by its own tests.

## Libraries

Server: FastAPI, Starlette, Uvicorn, Pydantic, httpx, cryptography, email-validator, icalendar,
recurring-ical-events (all MIT, BSD or Apache 2.0). Web: Preact (MIT), built with esbuild (MIT)
and TypeScript (Apache 2.0).
