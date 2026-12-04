# 📦 PackFit 3D — E-Commerce Cartonization & Void-Space Optimizer

**Built for Arbiter Hacks V1 · Theme Track: Rethinking Waste**

> **Live Web App:** `https://your-packfit-3d-url.streamlit.app` *(replace after Streamlit Cloud deploy)*  
> **Demo Video:** `https://youtu.be/your-video-id` *(replace after uploading)*

PackFit 3D reduces e-commerce packaging waste **at the source** by replacing oversized shipping cartons and plastic air-pillow filler with mathematically right-sized boxes. Warehouse teams upload customer order CSVs to run a 3D extreme-point bin-packing engine, audit shipments against the **40% empty-space cap**, inspect Before-vs-After cartons in interactive 3D, and generate custom box catalogs tailored to their product mix.

---

## 🎯 The Waste Problem Targeted

- Direct-to-consumer e-commerce shipments average **~40% empty interior volume ("dead air")**, driving excessive corrugated cardboard consumption and single-use LDPE plastic void-fill.
- Under the **EU Packaging and Packaging Waste Regulation (PPWR)**, e-commerce and transport packaging faces a strict **40% maximum empty-space ratio** cap.
- Most small and mid-sized warehouses pack orders manually using a small set of standard boxes without 3D orientation optimization, systematically over-boxing multi-item orders.

---

## ✨ Key Features

1. **Original 3D Extreme-Point Bin-Packing Engine (`engine/packer.py`):**
   - Evaluates all **6 orthogonal 3D orientations** per item using a First-Fit Decreasing heuristic.
   - Tracks dynamic 3D corner anchor coordinates (`extreme_points`) with Axis-Aligned Bounding Box (AABB) collision checks and strict box-wall bounds verification.
   - Automatically enforces **+2.0 cm per-axis cushioning** around fragile items and splits overweight orders across multiple cartons safely.
2. **Executive Waste & EU Compliance Dashboard (`engine/waste_metrics.py`):**
   - Quantifies Before-vs-After empty-space ratio, corrugated cardboard saved (`kg`), plastic air-pillow volume avoided (`L` and `kg`), lifecycle $\text{CO}_2\text{e}$ avoided, and EU 40%-cap compliance jump.
   - Scales sample batch results to annual warehouse volume (`1,000` to `5,000,000` orders/year).
3. **Interactive 3D Carton Inspector (`engine/visualizer.py`):**
   - Renders side-by-side **3D WebGL (`Plotly Mesh3d`)** visualizations on a shared spatial scale so users visually inspect how an oversized carton shrinks into a right-sized box.
4. **Custom Box-Catalog Recommender (`engine/catalog_optimizer.py`):**
   - Uses deterministic pure-NumPy **K-Means++ clustering** on canonical 3D order envelopes to recommend `3–10` custom box dimensions tailored to a warehouse's actual order history.
5. **CSV Ingestion & WMS Manifest Export (`app.py`):**
   - Includes a 200-order sample dataset out of the box plus drag-and-drop CSV uploaders and one-click export of optimized packing manifests.

---

## 📐 Waste & Carbon Calculation Methodology

All environmental metrics in PackFit 3D are computed deterministically from box geometry and published packaging factors:

- **Corrugated Cardboard Surface Area ($A_{\text{board}}$):**
  $$A_{\text{board}} = \frac{2(LW + LH + WH) \times 1.15}{10{,}000} \quad (\text{m}^2)$$
  *(Includes a 15% allowance for overlapping top/bottom flaps and manufacturer glue tabs.)*
- **Corrugated Cardboard Mass ($M_{\text{board}}$):**
  $$M_{\text{board}} = A_{\text{board}} \times 0.55 \text{ kg/m}^2 \quad (\text{single-wall 200\# ECT corrugated board})$$
- **Empty-Space (Void) Ratio:**
  $$\text{Void Ratio} = \frac{V_{\text{box}} - \sum V_{\text{item, raw}}}{V_{\text{box}}}$$
  *(Shipments with $\text{Void Ratio} \le 0.40$ pass the EU 40% empty-space cap.)*
- **Plastic Void-Fill Eliminated:** Assumes **65%** of unused interior volume is filled with LDPE air pillows at **$0.012\text{ kg/L}$** ($12\text{ g/L}$).
- **Lifecycle $\text{CO}_2\text{e}$ Avoided:** Computed using **$0.94\text{ kg CO}_2\text{e/kg}$** for corrugated cardboard and **$2.10\text{ kg CO}_2\text{e/kg}$** for virgin LDPE film extrusion.

---

## 🗂️ Repository Structure

```text
packfit-3d/
├── data/
│   ├── generate_data.py        # Synthetic multi-item e-commerce order & box generator
│   ├── default_boxes.csv       # 8 standard warehouse carton sizes
│   └── sample_orders.csv       # 200 multi-item orders for instant testing
├── engine/
│   ├── __init__.py
│   ├── models.py               # Dataclasses for Item, Box, PlacedItem, PackedBox
│   ├── packer.py               # 3D Extreme-Point + 6-rotation bin-packing solver
│   ├── catalog_optimizer.py    # Pure-NumPy K-Means++ custom carton recommender
│   ├── waste_metrics.py        # Cardboard, plastic dunnage, CO2e & EU 40% audit
│   └── visualizer.py           # Interactive 3D Plotly Mesh3d carton & item renderer
├── tests/
│   └── test_packer.py          # Pytest unit tests (rotation, fragile pad, 3D overlap, weight)
├── app.py                      # 4-tab Streamlit web application
├── requirements.txt            # Python dependencies
└── README.md
```

---

## 🚀 Run Locally or in GitHub Codespaces

```bash
# 1. Install standard dependencies
pip install -r requirements.txt

# 2. Run automated unit tests
pytest -v

# 3. Launch the web application
streamlit run app.py
```

---

## 🙏 Acknowledgments & Originality Statement

- **Original Work:** All application modules (`engine/models.py`, `engine/packer.py`, `engine/catalog_optimizer.py`, `engine/waste_metrics.py`, `engine/visualizer.py`, `app.py`, `data/generate_data.py`, and `tests/test_packer.py`) were authored from scratch for Arbiter Hacks V1.
- **Open-Source Libraries Used (`requirements.txt`):**
  - [Streamlit](https://streamlit.io/) — Interactive web UI framework
  - [Plotly](https://plotly.com/python/) — Interactive 3D WebGL (`Mesh3d` / `Scatter3d`) and statistical charts
  - [Pandas](https://pandas.pydata.org/) & [NumPy](https://numpy.org/) — Tabular CSV processing and vectorized clustering math
  - [Pytest](https://pytest.org/) — Automated geometric and constraint verification tests
