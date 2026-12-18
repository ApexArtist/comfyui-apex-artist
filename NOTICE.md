# Apex Artist software notices

Copyright (c) 2024-2026 ApexArtist

On 2026-12-18 ApexArtist changed the distribution terms of the combined Apex Artist software to the GNU General Public License, version 3 only (GPL-3.0-only). You may redistribute and modify the covered software under the [full license](license.md). It comes without warranty, including any implied warranty of merchantability or fitness for a particular purpose.

The [original MIT notice](licenses/MIT.txt) is retained for previously MIT-licensed material. Existing MIT grants continue to apply to those copies. The GPL applies to the combined software in this distribution.

## ComfyUI and Apex CodecOPSD

Apex Artist uses [ComfyUI](https://github.com/Comfy-Org/ComfyUI), copyright its respective contributors, under GPLv3. The H3 block and reference socket definitions follow ComfyUI revision d165b10a4d38dd71a2e3202429fe8ce187b2cfb5 in comfy/ldm/minimax/model.py and comfy_extras/nodes_minimax_h3.py. Apex modifications as distributed on 2026-12-18 include reference-only LoRA application, video token selection, and Apex inputs and reporting.

Apex implements the method described in [On-Policy Codec Distillation for Efficient All-in-One Video Generation](https://arxiv.org/abs/2611.31184) using PyAV and estimated residuals. The [authors' implementation](https://github.com/Kiteretsu77/CodecOPSD/blob/main/LICENSE) has separate terms. No rights to that implementation are granted here.

## Other materials

- Obtain the [Ref2VA LoRA](https://huggingface.co/HikariDawn/CodecOPSD-H3-Ref2VA) separately. The [MiniMax H3 Community License](https://huggingface.co/HikariDawn/CodecOPSD-H3-Ref2VA/blob/main/LICENSE) sets conditions including territory and use restrictions. Model files are outside this software grant.
- This release includes no lens images. User-supplied media remain subject to their own terms.
