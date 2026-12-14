# Notice: code reused from the Observability Gambit harness

`code/runner.py` contains a Python port of parts of the Observability Gambit harness:

- the system prompt, the user prompt, the `legal_moves` and `threats` tool definitions and the `threats` logic (`internal/agent/prompt.go`);
- the move decision loop, move extraction and parsing, the illegal-move retry message and the fallback (`internal/agent/agent.go`);
- the request settings of the Anthropic Messages and OpenAI Responses clients (`internal/llm/anthropic.go`, `internal/llm/responses.go`).

`code/grade.py` follows the move grading of `internal/game/grade.go` (win-chance curve, thresholds, terminal positions).

Original work: Observability Gambit, Copyright the Observability Gambit authors, https://github.com/sonalgaud12/Observability-Gambit, licensed under the Apache License, Version 2.0. The files above were read from the fork https://github.com/nicolevanderhoeven/Observability-Gambit at commit `cf43c5221f06ca1fe42f729cab0d64cab3f4e3bc`.

Changes: ported from Go to Python; calls stream (time to first token is recorded); no OpenTelemetry export; transport failures re-queue the sample; the output cap is 16,384 tokens.

The code in this folder is the within-position pilot's (`../within-position-pilot/code/`) with the changes listed in each file's docstring. The Gemini client in `code/runner.py` is new and not part of the Observability Gambit harness; it sends the same prompt and tools through the Gemini API.

You may obtain a copy of the License at http://www.apache.org/licenses/LICENSE-2.0. Unless required by applicable law or agreed to in writing, software distributed under the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the License for the specific language governing permissions and limitations under the License.
