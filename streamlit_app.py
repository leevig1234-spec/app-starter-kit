# streamlit_app.py
import streamlit as st
import pandas as pd
import os
import datetime
import uuid
import plotly.express as px
# ---------- Page config ----------
st.set_page_config(page_title="Clinic Patient Intake + Doctor's Dashboard", layout="wide")

# ---------- CSV / Schema Migration ----------
CSV_FILE = "patient_records.csv"
REQUIRED_COLUMNS = [
    "id", "timestamp", "name", "age", "height", "weight", "bmi",
    "smoker","blood_group", "is_patient", "relationship", "visit_type",
    "purpose", "complaint_details", "diabetic", "bp_meds",
    "hypertension_derived"
]


def load_or_initialize_csv():
    # If missing, create with required columns
    if not os.path.exists(CSV_FILE):
        df_init = pd.DataFrame(columns=REQUIRED_COLUMNS)
        df_init.to_csv(CSV_FILE, index=False)
        return df_init

    # Load existing CSV
    df = pd.read_csv(CSV_FILE)

    # Add any missing columns (preserve existing data)
    for col in REQUIRED_COLUMNS:
        if col not in df.columns:
            df[col] = ""

    # Reorder to canonical order and drop extras
    df = df[REQUIRED_COLUMNS]

    # Save migrated CSV back
    df.to_csv(CSV_FILE, index=False)
    return df


def save_row(row: dict):
    df = load_or_initialize_csv()
    # Ensure all required keys exist in row
    for c in REQUIRED_COLUMNS:
        if c not in row:
            row[c] = ""
    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    df.to_csv(CSV_FILE, index=False)


# ---------- Utility functions ----------
def compute_bmi(weight, height):
    try:
        if height and height > 0:
            return round(weight / ((height / 100) ** 2), 1)
    except Exception:
        return None
    return None


def clinical_indicators_from_record(rec):
    indicators = []
    # Age indicator
    try:
        a = float(rec.get("age")) if rec.get("age") not in (None, "", "nan", 0) else None
    except Exception:
        a = None
    if a is not None:
        if a < 40:
            indicators.append(("Age", "warning", "Patient is under 40 — young-onset breast cancers can be biologically aggressive."))
        elif 40 <= a <= 60:
            indicators.append(("Age", "success", "Patient in typical diagnosis range (40–60)."))
        elif 61 <= a <= 70:
            indicators.append(("Age", "warning", "Older adult (61–70) — consider comorbidity screening."))
        else:
            indicators.append(("Age", "error", "Geriatric (>70) — evaluate frailty, geriatric assessment recommended."))

    # BMI indicator
    try:
        bmi = float(rec.get("bmi")) if rec.get("bmi") not in (None, "", "nan") else None
    except Exception:
        bmi = None
    if bmi is not None:
        if bmi < 18.5:
            indicators.append(("BMI", "warning", f"BMI {bmi} — underweight. Consider nutritional assessment before major treatment."))
        elif 18.5 <= bmi < 25:
            indicators.append(("BMI", "success", f"BMI {bmi} — in normal range."))
        elif 25 <= bmi < 30:
            indicators.append(("BMI", "warning", f"BMI {bmi} — overweight. Metabolic risks may affect prognosis."))
        else:
            indicators.append(("BMI", "error", f"BMI {bmi} — obese. Associated with worse outcomes for some cancers."))

    # Diabetes
    if rec.get("diabetic", "") == "Yes":
        indicators.append(("Diabetes", "warning", "Patient has diabetes — monitor glucose during chemotherapy and steroid use."))

    # BP meds -> Hypertension derived
    bp = rec.get("bp_meds", "")
    if bp == "Yes":
        indicators.append(("Hypertension", "warning", "Patient is taking BP medication — implies hypertension; monitor BP during treatment."))
    elif bp == "I don't know":
        indicators.append(("Hypertension", "info", "BP medication status unknown — check vitals and history."))

    # High risk: elderly + comorbidity
    has_comorb = (rec.get("diabetic", "") == "Yes") or (rec.get("bp_meds", "") == "Yes")
    if a is not None and a > 70 and has_comorb:
        indicators.append(("High risk", "error", "Elderly patient with comorbidity — consider comprehensive geriatric assessment and tailored therapy."))

    return indicators


# ---------- UI ----------
st.title("Breast Cancer Clinic — Patient Intake & Doctor Dashboard")

# load CSV (migrates if needed)
_ = load_or_initialize_csv()

# if os.path.exists(file_path):
#     df = pd.read_csv(file_path)
# tab_form, tab_dashboard = st.tabs(["📝 Patient Form", "🩺 Doctor Dashboard"])
tab_intake, tab_dashboard, tab_analytics = st.tabs(
    ["Patient Intake", "Doctor Dashboard", "Clinical Analytics"]
)

# ---------------- Patient Intake Tab ----------------
with tab_intake:
    st.header("Patient Intake Form")
    with st.form("patient_intake_form", clear_on_submit=False):
        # Basic top row: name + hint
        c_name, c_hint = st.columns([3, 1])
        with c_name:
            name = st.text_input("Full name of patient")
        with c_hint:
            st.caption("Fields marked optional are not required.")
        # Four in one row
        c1, c2, c3, c4, c5 = st.columns(5)
        with c1:
            age = st.number_input("Age", min_value=0, max_value=120, step=1, value=35)
        with c2:
            weight = st.number_input("Weight (kg)", min_value=0.0, step=0.1, value=60.0)
        with c3:
            height = st.number_input("Height (cm)", min_value=0.0, step=0.1, value=160.0)
        with c4:
            blood_group = st.selectbox("Blood Group", ["A+", "A-", "B+", "B-", "O+", "O-", "AB+", "AB-", "I don't know"])
        with c5:
            smoker = st.radio("Do you have history of smoking?",["Yes","No"],index=1)
        st.subheader("Visit Information")
        is_patient = st.radio("Are you the patient?", ["Yes", "No"], index=0)
        relationship = "Patient (self)"
        if is_patient == "No":
            relationship = st.selectbox("What is your relationship to the patient?", ["Parent", "Guardian", "Family Member", "Friend", "Caregiver", "Other"])

        visit_type = st.radio("Type of visit", ["First Visit", "Follow-up Visit"])
        purpose = st.radio("Reason for today's visit", ["Routine check-up", "Specific complaint"])
        complaint_details = ""
        if purpose == "Specific complaint":
            complaint_details = st.text_area("Please describe the complaint", height=120)

        st.subheader("Medical History (short)")
        diabetic = st.radio("Is the patient diabetic?", ["Yes", "No", "I don't know"], index=1)
        bp_meds = st.radio("Is the patient taking BP medication?", ["Yes", "No", "I don't know"], index=1)

        # derive hypertension simply from BP meds
        if bp_meds == "Yes":
            hypertension_derived = "Yes"
        elif bp_meds == "No":
            hypertension_derived = "No"
        else:
            hypertension_derived = "I don't know"

        submit_btn = st.form_submit_button("Submit and Save")

        if submit_btn:
            # compute bmi
            bmi = compute_bmi(weight, height)
            rec_id = str(uuid.uuid4())[:8]
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            row = {
                "id": rec_id,
                "timestamp": timestamp,
                "name": name,
                "age": age,
                "height": height,
                "weight": weight,
                "bmi": bmi,
                "smoker":smoker,
                "blood_group": blood_group,
                "is_patient": is_patient,
                "relationship": relationship,
                "visit_type": visit_type,
                "purpose": purpose,
                "complaint_details": complaint_details,
                "diabetic": diabetic,
                "bp_meds": bp_meds,
                "hypertension_derived": hypertension_derived
            }
            save_row(row)

            st.success("Patient details saved!")
            # Immediate summary
            st.write("### Summary")
            st.write(f"**Patient Name:** {name}")
            st.write(f"**Age:** {age}")
            st.write(f"**Height:** {height} cm")
            st.write(f"**Weight:** {weight} kg")
            if bmi:
                st.write(f"**BMI:** {bmi}")
            st.write(f"**Blood Group:** {blood_group}")
            st.write(f"**Are you the patient?:** {is_patient}")
            st.write(f"**Relationship:** {relationship}")
            st.write(f"**Visit Type:** {visit_type}")
            st.write(f"**Purpose:** {purpose}")
            if complaint_details:
                st.write(f"**Complaint:** {complaint_details}")
            st.write(f"**Diabetic:** {diabetic}")
            st.write(f"**On BP meds:** {bp_meds}")
            st.write(f"**Hypertension (derived):** {hypertension_derived}")

            # clinical indicators
            indicators = clinical_indicators_from_record(row)
            if indicators:
                st.markdown("## Clinical Indicators (auto-generated)")
                for title, level, msg in indicators:
                    if level == "success":
                        st.success(f"**{title}:** {msg}")
                    elif level == "warning":
                        st.warning(f"**{title}:** {msg}")
                    elif level == "error":
                        st.error(f"**{title}:** {msg}")
                    else:
                        st.info(f"**{title}:** {msg}")

# ---------------- Clinical Analytics Tab ----------------
with tab_analytics:
    st.header("Clinical Analytics Dashboard")

    CSV_FILE = "patient_records.csv"

    if not os.path.exists(CSV_FILE):
        st.warning("No patient data found. Please add patients via the Intake Form.")
    else:
        df = pd.read_csv(CSV_FILE)

        if df.empty:
            st.warning("Patient database is empty.")
        else:
            # Create tabs inside analytics
            tab1, tab2 = st.tabs(["Population Stats", "Raw Data"])

            with tab1:
                st.subheader("Patient Demographics")

                # ---- Blood Group Distribution ----
                if "blood_group" in df.columns:
                    fig_blood = px.bar(
                        df,
                        x="blood_group",
                        title="Distribution of Blood Groups",
                        color="blood_group"
                    )
                    st.plotly_chart(fig_blood, use_container_width=True)

                # ---- Age Distribution ----
                if "age" in df.columns:
                    fig_age = px.histogram(
                        df,
                        x="age",
                        nbins=10,
                        title="Patient Age Distribution"
                    )
                    st.plotly_chart(fig_age, use_container_width=True)

                # ---- Age Buckets (clinically useful) ----
                st.subheader("Age-based Risk Buckets")

                df["age_bucket"] = pd.cut(
                    df["age"],
                    bins=[0, 30, 50, 70, 120],
                    labels=["<30", "30–50", "50–70", "70+"]
                )

                fig_bucket = px.bar(
                    df,
                    x="age_bucket",
                    title="Patients by Age Group (Prognostic Relevance)",
                    color="age_bucket"
                )
                st.plotly_chart(fig_bucket, use_container_width=True)

            with tab2:
                st.subheader("Raw Patient Data")
                st.dataframe(
                    df.sort_values("timestamp", ascending=False),
                    use_container_width=True
                )

# ---------------- Doctor Dashboard Tab ----------------
with tab_dashboard:
    st.header("Doctor Dashboard — Submitted Patients")
    df = load_or_initialize_csv()
    
    # Ensure IDs are strings
    df['id'] = df['id'].astype(str)

    # ----- Dashboard metrics -----
    col_a, col_b, col_c, col_d = st.columns(4)
    col_a.metric("Total submissions", len(df))
    col_b.metric("First visits", int((df['visit_type'] == "First Visit").sum()))
    col_c.metric("Follow-ups", int((df['visit_type'] == "Follow-up Visit").sum()))
    col_d.metric("Patients on BP meds", int((df['bp_meds'] == "Yes").sum()))

    st.markdown("---")

    # ----- Filters -----
    st.subheader("Filter submissions")
    f1, f2, f3, f4 = st.columns([2, 2, 2, 2])
    with f1:
        name_filter = st.text_input("Filter by name (contains)")
    with f2:
        min_age, max_age = st.slider("Age range", 0, 120, (0, 120))
    with f3:
        visit_filter = st.selectbox("Visit type", ["All", "First Visit", "Follow-up Visit"])
    with f4:
        bp_filter = st.selectbox("On BP meds", ["All", "Yes", "No", "I don't know"])

    df_filtered = df.copy()
    if name_filter:
        df_filtered = df_filtered[df_filtered['name'].str.contains(name_filter, case=False, na=False)]
    df_filtered = df_filtered[df_filtered['age'].between(min_age, max_age)]
    if visit_filter != "All":
        df_filtered = df_filtered[df_filtered['visit_type'] == visit_filter]
    if bp_filter != "All":
        df_filtered = df_filtered[df_filtered['bp_meds'] == bp_filter]

    st.markdown(f"### Showing {len(df_filtered)} / {len(df)} records")

    # ----- Download filtered CSV -----
    if not df_filtered.empty:
        csv_bytes = df_filtered.to_csv(index=False).encode('utf-8')
        st.download_button("Download filtered CSV", csv_bytes, file_name="patient_filtered.csv", mime="text/csv")

    st.markdown("---")

    # ----- Add clinical flags column -----
    def get_flags(rec):
        indicators = clinical_indicators_from_record(rec)
        # return symbols for table
        flags = []
        for title, level, msg in indicators:
            if level == "success":
                flags.append("✅")
            elif level == "warning":
                flags.append("⚠️")
            elif level == "error":
                flags.append("❌")
            else:
                flags.append("ℹ️")
        return " ".join(flags)

    if not df_filtered.empty:
        df_filtered_display = df_filtered.copy()
        df_filtered_display['Flags'] = df_filtered_display.apply(get_flags, axis=1)

        st.subheader("Patient submissions table (with flags)")
        st.dataframe(df_filtered_display.sort_values("timestamp", ascending=False), use_container_width=True)

        # ----- Inspect a patient safely -----
        st.markdown("### Inspect a patient")
        selection_list = [
            f"{row['id']} | {row['name']} | {row['timestamp']}"
            for _, row in df_filtered.sort_values("timestamp", ascending=False).iterrows()
        ]
        if selection_list:
            sel_string = st.selectbox("Select patient (id | name | timestamp)", options=selection_list)
            selected_key = sel_string.split(" | ")[0]

            df_match = df_filtered[df_filtered["id"] == selected_key]
            if df_match.empty:
                st.warning("No record found for the selected patient.")
            else:
                rec = df_match.iloc[0].to_dict()

                left, right = st.columns([2, 2])
                with left:
                    st.write("#### Basic info")
                    st.write(f"**Name:** {rec.get('name')}")
                    st.write(f"**Age:** {rec.get('age')}")
                    st.write(f"**Height:** {rec.get('height')} cm")
                    st.write(f"**Weight:** {rec.get('weight')} kg")
                    st.write(f"**BMI:** {rec.get('bmi')}")
                    st.write(f"**Blood group:** {rec.get('blood_group')}")
                    st.write(f"**Relationship:** {rec.get('relationship')}")
                    st.write(f"**Visit type:** {rec.get('visit_type')}")
                    st.write(f"**Submitted:** {rec.get('timestamp')}")
                with right:
                    st.write("#### Medical / Complaint")
                    st.write(f"**Diabetic:** {rec.get('diabetic')}")
                    st.write(f"**BP meds:** {rec.get('bp_meds')}")
                    st.write(f"**Hypertension (derived):** {rec.get('hypertension_derived')}")
                    st.write(f"**Purpose:** {rec.get('purpose')}")
                    if rec.get('complaint_details'):
                        st.write(f"**Complaint details:** {rec.get('complaint_details')}")

                # Clinical indicators
                indicators = clinical_indicators_from_record(rec)
                st.markdown("#### Clinical indicators")
                if not indicators:
                    st.info("No clinical flags for this patient.")
                else:
                    for title, level, msg in indicators:
                        if level == "success":
                            st.success(f"**{title}:** {msg}")
                        elif level == "warning":
                            st.warning(f"**{title}:** {msg}")
                        elif level == "error":
                            st.error(f"**{title}:** {msg}")
                        else:
                            st.info(f"**{title}:** {msg}")
        else:
            st.info("No patients available to select.")
    else:
        st.info("No records match the current filters.")

# --------------------connect to database-----------------------------------
    st.divider()
    st.header("Population-Level Breast Cancer Insights")

    url = "https://datahub.io/core/breast-cancer/r/breast-cancer.csv"
    df = pd.read_csv(url)

    st.success("Loaded public breast cancer research dataset")

    st.caption(
        "Population-level data for contextual insight only. "
        "Not diagnostic or prognostic."
    )

    show_corr = st.toggle("Show Age vs Tumor Aggressiveness")

    if show_corr:
        fig = px.box(
            df,
            x="age",
            y="deg-malig",
            title="Age Group vs Tumor Aggressiveness (Degree of Malignancy)",
            labels={
                "age": "Age at Diagnosis (grouped)",
                "deg-malig": "Tumor Aggressiveness (1=Low, 3=High)"
            }
        )
        st.plotly_chart(fig, use_container_width=True)

        corr = df[["deg-malig"]].join(
            df["age"].astype("category").cat.codes.rename("age_code")
        ).corr().iloc[0,1]

        st.metric("Age–Aggressiveness Correlation (ρ)", round(corr, 3))

    # disclaimer    
    st.info(
        "This visualization reflects trends observed in public research datasets. "
        "It does not predict individual diagnosis, tumor subtype, stage, or prognosis."
    )

