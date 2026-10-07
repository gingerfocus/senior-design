# One-year design and prototyping budget

Prepared 30 September 2026. Currency: USD. Planning period: October 2026–September 2027.

**Request $35,000 for a year of filter development at two designs per month.** The itemized estimate is **$33,573.12**, including an assumed sales-tax allowance and 15% contingency. This funds 24 four-band designs, two populated copies of each design, expensive varactor experiments, and reusable switching/control fixtures. If two resonators per band become necessary, allow approximately **$50,000** instead. These are materials and prototyping budgets; they assume university access to microwave instruments, HFSS, and assembly tools.

The [editable line-item CSV](annual-budget.csv) contains quantities, unit costs, price status, and source links. Distributor listings are price references accessed during this research, not supplier quotations or reservations. Recheck prices, stock, tariffs, and minimum orders before purchasing.

## What counts as a design

The [HFSS plan](hfss-configurations.md) describes four separate two-port coupons, one per coarse frequency band, selected by input and output SP4Ts. The budget treats one design as a complete set of four coupon layouts. It does not multiply the annual schedule by all three proposed topology families: the 24 design slots cover experiments across those families and subsequent revisions.

| Assumption | Annual quantity |
|---|---:|
| Design releases: 2/month × 12 months | 24 |
| Populated copies per release | 2 |
| Complete four-band prototype sets | 48 |
| RF coupons: 48 × 4 | 192 |
| Resonators per coupon, baseline | 1 |
| Individual varactors per resonator: anti-series pair | 2 |
| Varactors installed: 192 × 2 | 384 |
| Varactor requirement with 25% replacement/experiment stock | 480 |
| Mixed varactor purchase, rounded to order quantities | 500 |
| SMA launches installed: 192 × 2 | 384 |
| SMA launches purchased, including 25% reserve | 480 |

The second copy is a duplicate of the released layout for repeatability or destructive/rework experiments. A new layout revision uses another of the 24 release slots; a third fabrication of every design would require additional funding. Bare spare boards are covered by the fabrication allowance, but only two copies of each design are populated. The 25% diode stock covers lost/damaged parts, bias mistakes, replacement during tuning, and characterization trials. It is a planning reserve, not a measured failure rate.

Switches, the controller, DACs, bias supplies, optical sensor, and RF cables are reused across coupon sets. This is a bench research program, not 48 independently equipped deliverable devices. One switch fixture selects the four coupons under test. Four control/bias sets allow experiments and spares without buying a controller for every design.

## Research basis and component candidates

| Component | Why it is relevant | Observed USD price / purchasing constraint | Budget treatment |
|---|---|---|---|
| MACOM MA46H120 flip-chip varactor | Zeng and Bai use this part in a three-cell varactor-loaded DGS filter; low interconnect parasitics make it a useful experimental candidate. | Mouser: $6.40 each at 200; minimum and multiple 200. | 200 pieces, $1,280. |
| MACOM MA46H201-1056 packaged varactor | Li et al. use the MA46H201 family in coupled-microstrip notch work. The available -1056 package is a price/model candidate; the paper does not establish that suffix as a drop-in reproduction. | Mouser listing: $36.02 at 50 and $34.86 at 100; minimum/multiple 50. | 250 pieces at a conservative $35 allowance, $8,750; obtain a 250-piece quotation. |
| MACOM MA46H070-1056 packaged GaAs varactor | Alternative capacitance/Q/package experiment from the manufacturer's tuning-varactor family; no claim that the reviewed notch papers used this exact part. | Mouser: $32.51 at 50, $37.89 at 10, $45.29 singly. | 50 pieces, $1,625.50. |
| MACOM MADP-000907-14020P PIN diode | Manufacturer identifies it as a solderable flip-chip PIN part for microwave switching. Useful for separate switching/mute experiments. | DigiKey lists $6.13 singly, with smaller unit prices at volume. | 100 experimental pieces at $6.13, $613. They are not a required part on every coupon. |
| pSemi PE42542 / EK42542-03 SP4T selector | Matches the two-switch architecture in the project plan; rated through 18 GHz. | DigiKey evaluation board: $617.92 each, available to order. | Two reusable evaluation boards, $1,235.84. |
| MCP4725 DAC breakout | Matches the firmware's I2C bias-command interface. | Adafruit: $4.95 singly; $4.46 at 10–99. | Eight boards at $4.95, $39.60. |
| TI OPA197 bias amplifier | Manufacturer specifies operation up to 36 V and precision DC output; a candidate for amplifying the DAC voltage. | No exact SKU quotation captured for this budget. | Eight amplifiers at a $5 allowance, plus separate power modules and control PCBs. |
| Coilcraft 0402HP RF inductors | Useful tuning/bias experiment stock; low-nH values have microwave self-resonance data and models. | Manufacturer's C403 kit: 54 values × 20 pieces, $120. | One kit. Most values will remain unused; do not count all 1,080 pieces as annual consumption. |
| RF capacitors and bias resistors | DC blocking, RF compensation, and the plan's 100 kΩ–1 MΩ bias/reference paths. | Final values and RF models remain unselected. | 600 high-Q/C0G RF capacitors at $1; 1,000 resistors at $0.05. |
| SMA end launches | Each standalone coupon needs two connectors for measurement. | Molex 73251-1150 is an 18 GHz price reference; listed USD prices span roughly $6–$8 depending on quantity. | 480 at an $8 allowance; buy a launch geometry compatible with the actual 0.508 mm dielectric/finished board thickness. |

The mixed varactor stock allocates 40% to MA46H120, 50% to MA46H201-1056, and 10% to MA46H070-1056. This allocation is a research assumption reflecting the request to explore expensive parts, not a validated BOM. The three parts require compatible layouts and separate calibration; a spare of another family may not replace a failed part directly.

Published filters span very different component counts. Zeng and Bai use three MA46H120 varactors; Li et al. use nine pairs of resonators, with an anti-series varactor pair in each resonator. That implies **36 individual varactors** in Li's complete filter, by counting the published topology. This project's one-resonator-per-coupon starting point cannot inherit the paper's measured rejection. Adding stages is the largest foreseeable materials-cost increase. [Zeng and Bai, publisher paper](https://www.jstage.jst.go.jp/article/elex/18/10/18_18.20210154/_article/-char/en); [Li et al., full paper](https://ietresearch.onlinelibrary.wiley.com/doi/10.1049/el.2019.1855).

Do not copy the papers' bias voltages into the current parts list. Verify the exact part's recommended reverse-bias ceiling, capacitance range, package model, and transients. MACOM lists 22 V breakdown for MA46H201-1056; Li's reported 25 V operating point is not authorization to apply that voltage to this stocked suffix. Also, the MA46H120's manufacturer breakdown rating differs from a distributor's reverse-voltage field. Use manufacturer data for circuit limits. [MACOM MA46H201-1056](https://www.macom.com/products/product-detail/MA46H201-1056); [MACOM MA46H120](https://www.macom.com/products/product-detail/MA46H120).

## Annual cost

| Category | Basis | Annual cost |
|---|---|---:|
| Varactors | 200 MA46H120 + 250 MA46H201-1056 + 50 MA46H070-1056 | $11,655.50 |
| Other diodes and passive stock | 100 PIN diodes, 600 RF capacitors, 1,000 resistors, one inductor kit | $1,383.00 |
| RF board fabrication | 24 release batches × $250 | $6,000.00 |
| SMA launches | 480 × $8 | $3,840.00 |
| Reusable switching and control | Two SP4T evaluation boards, four ESP32 boards, eight DACs, eight amplifiers, four bias supplies, four control PCB/harness sets, four MAX30102 modules | $1,775.44 |
| RF cables and fixture accessories | 12 cables × $50; $500 adapters/terminations/DC-block/fixture allowance | $1,100.00 |
| Assembly consumables | Flux, solder, epoxy where appropriate, cleaning, tips, labels, storage and rework consumables | $600.00 |
| Shipping | 12 consolidated monthly shipments × $50 | $600.00 |
| **Subtotal** | | **$26,953.94** |
| Assumed sales-tax allowance | 8.5% × $26,353.94 goods, excluding shipping | $2,240.08 |
| Contingency | 15% × (subtotal + tax) | $4,379.10 |
| **Annual total** | | **$33,573.12** |
| **Recommended request** | Rounded funding envelope | **$35,000** |

Equivalent annual averages: **$2,797.76/month** or **$1,398.88/design release**. The $35,000 request corresponds to $2,916.67/month. Purchases will be uneven because diode minimum orders and fixtures require money up front.

The PCB allowance assumes all four coupons can be panelized in one release batch, with at least two copies available to populate and extra bare copies for rework. It includes allowance for setup, controlled dimensions and small-batch overhead, but excludes paid assembly. JLCPCB advertises high-frequency boards starting at $47; an earlier official Rogers offer was $99.50 for five 100 × 100 mm boards. Neither is a quote for this geometry and exact stackup. The $250 allowance is deliberately higher, and must be replaced by a fabricator quotation after the panel and 0.508 mm dielectric stackup are settled. Finished-board thickness and dielectric thickness are different quantities. [Current fabrication capabilities](https://jlcpcb.com/pcb-fabrication/high-frequency-pcb); [official Rogers offer and substrate options](https://jlcpcb.com/news/rogers-ptfe-high-frequency-pcb-available).

The 8.5% tax rate is an illustrative budgeting input, not a statement of the applicable tax rate. Apply the purchaser's location and exemption status. Contingency covers moderate price changes, incidental tariffs and extra parts, but not a guaranteed allowance for any particular tariff or a major instrument purchase.

## Scope and price sensitivity

| Scenario | Varactor purchase | Estimated total, same non-varactor budget and tax/contingency method |
|---|---|---:|
| Baseline mixed research stock, one resonator/band | 500 total | $33,573 |
| MA46H120-only experiment program | 600 at $6.40 allowance; rounded to 200-piece lots | $23,821 |
| Entire program uses expensive MA46H201-1056 | 500 at $35 allowance | $40,866 |
| Two resonators in every band | 400 MA46H120 + 500 MA46H201-1056 + 100 MA46H070-1056 | $48,116 before extra stage-dependent passives |

The two-resonator case installs 768 varactors, requires 960 with 25% reserve, and purchases 1,000. Its listed diode cost is $23,311 using conservative baseline unit allowances. Extra capacitors and bias resistors bring the funding target to about **$50,000** if board size stays within the same fabrication allowance. Larger panels or additional fabrication rounds can increase it further.

If “two designs per month” means **single-band coupons**, the baseline overstates varactor consumption fourfold: 24 × 2 copies × 2 varactors = 96 installed, or 120 including 25% reserve. If it means one populated copy of each complete four-band design, consumption halves to 192 installed and 240 including reserve. Procurement does not fall proportionally because of minimum orders, fixture costs and PCB setup. Recalculate the CSV under the intended definition before requesting a smaller budget.

The PE42542 is a procurement concern. The manufacturer's current ordering code is **PE42542C-X**; Richardson lists $31.60 at a **500-piece minimum**, a $15,800 order. Mouser's older B revision is listed as end of life with little stock. Therefore the base budget uses two reusable evaluation boards, not an unsupported assumption that 96 bare ICs can be purchased at the reel price. If independent selector boards are required for every prototype, get small-quantity quotations for a suitable current SP4T or redesign the switch stage. [Current pSemi datasheet, ordering table](https://www.psemi.com/pdf/datasheets/pe42542ds.pdf); [Richardson C-revision listing](https://shop.richardsonrfpd.com/Products/Product/PE42542C-X); [Mouser B-revision listing](https://www.mouser.com/ProductDetail/pSemi/PE42542B-X?qs=Cb2nCFKsA8oq%2F4PH0cIh1Q%3D%3D).

## Purchasing schedule and exclusions

Start with the reusable fixtures, the 200-piece MA46H120 lot, a 50-piece MA46H201-1056 lot, and small quantities of the alternative varactor. Characterize package parasitics and assembly yield before committing to the rest of the premium stock. Buy capacitors/resistors as value assortments; replenish selected values once measured designs establish demand. Consolidate orders monthly and fabricate two releases per month. Keep unused stock labelled by family, lot and bias limit.

The base estimate assumes access to a calibrated VNA covering at least 8 GHz, suitable calibration standards, RF sources, a spectrum analyzer/receiver, oscilloscope, bench supplies, microscope/reflow tools, and HFSS licensing. It does not include buying or renting those assets, labor, paid specialist flip-chip assembly, publication/travel, or a finished autonomous blocker receiver. The fixtures/accessories allowance supplies routine interconnect items, not a complete precision VNA calibration kit.

The [blocker-control plan](blocker-control.md) still lacks a selected frequency-resolving RF front end. Keep a **separate provisional $3,000 development reserve** for initial detector/front-end experiments if that work is required this year; this is an engineering allowance without a selected BOM and does not promise a complete 2–8 GHz receiver. An amplitude detector or a diode alone cannot identify an unknown blocker frequency. Confirm receiver architecture and instrument access before calling this a complete system budget. With this reserve, a **$40,000 request** provides a reasonable rounded envelope for the baseline filter program plus early sensing work.

For a fully costed labor budget, an initial assumption of 20–40 hours per release implies 480–960 engineering hours annually. Multiply by the institution's actual loaded hourly rate; labor is excluded from all totals above.

## Price and specification references

- [MA46H120, Mouser](https://www.mouser.com/en/ProductDetail/MACOM/MA46H120?qs=3Wmz%2FrCSAaGqNWW5H0yX0w%3D%3D).
- [MA46H201-1056, Mouser](https://www.mouser.com/ProductDetail/MACOM/MA46H201-1056?qs=zQS7eqYV0KQIumOwT2zQRg%3D%3D).
- [MA46H070-1056, Mouser](https://www.mouser.com/en/ProductDetail/MACOM/MA46H070-1056?qs=zQS7eqYV0KQ%2FZ8WEVK3vxQ%3D%3D).
- [MADP-000907-14020P, DigiKey](https://www.digikey.com/en/products/detail/macom-technology-solutions/MADP-000907-14020P/12639708); [manufacturer datasheet](https://cdn.macom.com/datasheets/MADP-000907-14020x.pdf).
- [EK42542-03, DigiKey](https://www.digikey.com/en/products/detail/psemi/EK42542-03/22251049).
- [MCP4725 breakout, Adafruit](https://www.adafruit.com/product/935).
- [OPA197, TI](https://www.ti.com/product/OPA197/part-details/OPA197IDR).
- [Coilcraft 0402HP-1N0 and C403 kit](https://www.coilcraft.com/en-us/products/rf/ceramic-core-chip-inductors/0402-%281005%29/0402hp/0402hp-1n0/).
- [Molex SMA launch, USD distributor reference](https://www.mouser.co.za/ProductDetail/Molex/73251-1150?qs=wUVoC1r15A9suyHDcEhR4Q%3D%3D). This is a price benchmark, not a selected thin-board footprint.
- [MAX30102 module, RAKwireless, $19 benchmark](https://store.rakwireless.com/products/wisblock-heart-rate-sensor-rak12012). Its host connector requires adaptation; the $20 module allowance does not establish wiring or firmware compatibility.
