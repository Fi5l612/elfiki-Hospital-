-- =====================================================
-- website_addon.sql — website add-on for schema_eer.sql
--
-- schema_eer.sql creates hospital_db. This file adds what the
-- website needs on top of it (new columns, tables, staff and logins).
--
-- Run it AFTER schema_eer.sql, and run it again every time you
-- re-run schema_eer.sql (because that one drops the database):
--
--   mysql -u root -p < sql/schema_eer.sql
--   mysql -u root -p < sql/website_addon.sql
-- =====================================================

USE hospital_db;

-- -----------------------------------------------------
-- 1) Hospital: name + contact details
-- -----------------------------------------------------
ALTER TABLE hospital
    ADD COLUMN phone   VARCHAR(30)  NULL,
    ADD COLUMN email   VARCHAR(120) NULL,
    ADD COLUMN address VARCHAR(255) NULL;

UPDATE hospital
SET name    = 'Elfiki-hospital',
    phone   = '+966 11 000 0000',
    email   = 'info@elfiki-hospital.sa',
    address = 'Riyadh, Saudi Arabia'
WHERE hospital_id = 1;

-- -----------------------------------------------------
-- 2) Employees: phone, role, password and active flag
--    emp_id is already the PRIMARY KEY in your design,
--    so it is also the ID employees log in with.
--    role decides what each person sees after login.
--    password_hash NULL = the default password (pass123);
--    the app replaces it with a secure hash on first login,
--    and every employee can change it from their dashboard.
--    is_active = 0 means the employee was kicked (their history is kept).
-- -----------------------------------------------------
ALTER TABLE employee
    ADD COLUMN phone         VARCHAR(30)  NULL,
    ADD COLUMN role          ENUM('CEO', 'HR', 'PHARMACIST', 'DOCTOR', 'STAFF') NOT NULL DEFAULT 'STAFF',
    ADD COLUMN password_hash VARCHAR(255) NULL,
    ADD COLUMN is_active     TINYINT(1)   NOT NULL DEFAULT 1;

-- Visitors get a phone number too (Book a Visit page)
ALTER TABLE visitor ADD COLUMN phone VARCHAR(30) NULL;

-- -----------------------------------------------------
-- 3) Patients: phone number, and a third type for appointments
--    CRITICAL / STABLE = admitted (they have an ICU bed or a ward, from your EER design).
--    OUTPATIENT = someone who only books an appointment (no bed, no subtype row).
--    Appointments point to this table with a FOREIGN KEY (section 7).
-- -----------------------------------------------------
ALTER TABLE patient
    MODIFY COLUMN patient_type ENUM('CRITICAL', 'STABLE', 'OUTPATIENT') NOT NULL,
    ADD COLUMN phone VARCHAR(30) NULL;

CREATE INDEX idx_patient_name_phone ON patient (full_name, phone);

-- Treatments get an end date: NULL = still admitted, a date = discharged that day.
-- Ended treatments are kept as history.
ALTER TABLE treatment ADD COLUMN end_date DATE NULL;

-- -----------------------------------------------------
-- 4) Five specialist clinics for appointments, two doctors each
--    (type 'Specialty' = shown on the Book an Appointment page).
--    Two doctors per clinic means that when one is kicked, their
--    upcoming appointments can be moved to the other one.
-- -----------------------------------------------------
INSERT INTO department (hospital_id, name, type, overseer_dept_id) VALUES
    (1, 'Dentistry',   'Specialty', 4),
    (1, 'Psychology',  'Specialty', 4),
    (1, 'Cardiology',  'Specialty', 4),
    (1, 'Dermatology', 'Specialty', 4),
    (1, 'Orthopedics', 'Specialty', 4);

-- Doctors hired with your sp_hire_employee procedure
SET @d = (SELECT dept_id FROM department WHERE hospital_id = 1 AND name = 'Dentistry');
CALL sp_hire_employee('Dr. Reem Al-Shehri',     @d, 'MEDICAL', 'Dentist',            NULL, NULL, @e);
CALL sp_hire_employee('Dr. Lama Al-Harbi',      @d, 'MEDICAL', 'Dentist',            NULL, NULL, @e);

SET @d = (SELECT dept_id FROM department WHERE hospital_id = 1 AND name = 'Psychology');
CALL sp_hire_employee('Dr. Turki Al-Barqi',     @d, 'MEDICAL', 'Psychologist',       NULL, NULL, @e);
CALL sp_hire_employee('Dr. Nasser Al-Otaibi',   @d, 'MEDICAL', 'Psychologist',       NULL, NULL, @e);

SET @d = (SELECT dept_id FROM department WHERE hospital_id = 1 AND name = 'Cardiology');
CALL sp_hire_employee('Dr. Sultan Al-Qahtani',  @d, 'MEDICAL', 'Cardiologist',       NULL, NULL, @e);
CALL sp_hire_employee('Dr. Abeer Al-Dossary',   @d, 'MEDICAL', 'Cardiologist',       NULL, NULL, @e);

SET @d = (SELECT dept_id FROM department WHERE hospital_id = 1 AND name = 'Dermatology');
CALL sp_hire_employee('Dr. Hessa Al-Anazi',     @d, 'MEDICAL', 'Dermatologist',      NULL, NULL, @e);
CALL sp_hire_employee('Dr. Faisal Al-Shammari', @d, 'MEDICAL', 'Dermatologist',      NULL, NULL, @e);

SET @d = (SELECT dept_id FROM department WHERE hospital_id = 1 AND name = 'Orthopedics');
CALL sp_hire_employee('Dr. Majed Al-Ghamdi',    @d, 'MEDICAL', 'Orthopedic Surgeon', NULL, NULL, @e);
CALL sp_hire_employee('Dr. Noura Al-Subaie',    @d, 'MEDICAL', 'Orthopedic Surgeon', NULL, NULL, @e);

-- -----------------------------------------------------
-- 5) Roles
-- -----------------------------------------------------
-- Every medical employee except nurses is a doctor
UPDATE employee e
JOIN medical_staff m ON m.emp_id = e.emp_id
SET e.role = 'DOCTOR'
WHERE m.specialty <> 'Nursing';

-- HR: employee 4 (was "Noura Ali", HR Manager) is now Nawaf Al-Muqrin
UPDATE employee SET full_name = 'Nawaf Al-Muqrin', role = 'HR' WHERE emp_id = 4;

-- Pharmacist: employee 3 (was "Khalid Saleh", Pharmacy dept) is now Faiseal Abo Zaid
UPDATE employee          SET full_name = 'Faiseal Abo Zaid', role = 'PHARMACIST' WHERE emp_id = 3;
UPDATE non_medical_staff SET job_title = 'Pharmacist' WHERE emp_id = 3;

-- CEO: Abdullah Al-Rasheed, in Administration, and general manager of hospital 1
CALL sp_hire_employee('Abdullah Al-Rasheed', 4, 'NON_MEDICAL', 'Chief Executive Officer', NULL, NULL, @ceo);
UPDATE employee SET role = 'CEO' WHERE emp_id = @ceo;
INSERT INTO general_manager VALUES (@ceo);
UPDATE hospital SET gm_emp_id = @ceo, gm_appointed_on = CURDATE() WHERE hospital_id = 1;
DELETE FROM general_manager WHERE emp_id = 4;   -- the HR manager is no longer the general manager

-- -----------------------------------------------------
-- 6) Employee IDs with at least 3 digits
--    The EER script numbers employees 1, 2, 3...; short IDs are easy to guess.
--    Here every employee gets a new 3-digit ID (the login ID), and every
--    table that points to employee is updated to the new number.
--    Foreign key checks are paused only while the numbers are swapped.
-- -----------------------------------------------------
CREATE TEMPORARY TABLE emp_new_id (
    full_name VARCHAR(120) PRIMARY KEY,
    new_id    INT NOT NULL UNIQUE
);
INSERT INTO emp_new_id VALUES
    ('Abdullah Al-Rasheed',    506),   -- CEO
    ('Nawaf Al-Muqrin',        412),   -- HR
    ('Faiseal Abo Zaid',       318),   -- Pharmacist
    ('Dr. Omar Hassan',        701),   -- Emergency
    ('Dr. Layla Nasser',       702),   -- Intensive Care
    ('Dr. Yousef Karim',       705),   -- hospital 2
    ('Amal Rahman',            606),   -- hospital 2
    ('Nurse Hana Saeed',       803),   -- Emergency (nurse)
    ('Dr. Reem Al-Shehri',     721),   -- Dentistry
    ('Dr. Lama Al-Harbi',      722),
    ('Dr. Turki Al-Barqi',     731),   -- Psychology
    ('Dr. Nasser Al-Otaibi',   732),
    ('Dr. Sultan Al-Qahtani',  741),   -- Cardiology
    ('Dr. Abeer Al-Dossary',   742),
    ('Dr. Hessa Al-Anazi',     751),   -- Dermatology
    ('Dr. Faisal Al-Shammari', 752),
    ('Dr. Majed Al-Ghamdi',    761),   -- Orthopedics
    ('Dr. Noura Al-Subaie',    762);

-- old ID -> new ID
CREATE TEMPORARY TABLE emp_map AS
SELECT e.emp_id AS old_id, n.new_id
FROM employee e JOIN emp_new_id n ON n.full_name = e.full_name;

SET FOREIGN_KEY_CHECKS = 0;
UPDATE employee              t JOIN emp_map m ON t.emp_id         = m.old_id SET t.emp_id         = m.new_id;
UPDATE general_manager       t JOIN emp_map m ON t.emp_id         = m.old_id SET t.emp_id         = m.new_id;
UPDATE medical_staff         t JOIN emp_map m ON t.emp_id         = m.old_id SET t.emp_id         = m.new_id;
UPDATE non_medical_staff     t JOIN emp_map m ON t.emp_id         = m.old_id SET t.emp_id         = m.new_id;
UPDATE medical_staff_license t JOIN emp_map m ON t.emp_id         = m.old_id SET t.emp_id         = m.new_id;
UPDATE payroll               t JOIN emp_map m ON t.emp_id         = m.old_id SET t.emp_id         = m.new_id;
UPDATE treatment             t JOIN emp_map m ON t.emp_id         = m.old_id SET t.emp_id         = m.new_id;
UPDATE prescription          t JOIN emp_map m ON t.emp_id         = m.old_id SET t.emp_id         = m.new_id;
UPDATE visit                 t JOIN emp_map m ON t.approved_by    = m.old_id SET t.approved_by    = m.new_id;
UPDATE department            t JOIN emp_map m ON t.manager_emp_id = m.old_id SET t.manager_emp_id = m.new_id;
UPDATE hospital              t JOIN emp_map m ON t.gm_emp_id      = m.old_id SET t.gm_emp_id      = m.new_id;
SET FOREIGN_KEY_CHECKS = 1;

DROP TEMPORARY TABLE emp_map;
DROP TEMPORARY TABLE emp_new_id;

-- New hires (from the HR page) get the next free ID above the highest one (804 and up)
ALTER TABLE employee AUTO_INCREMENT = 800;

-- Sample 10-digit phone numbers for everyone (05 + employee id)
UPDATE employee SET phone = CONCAT('05', LPAD(emp_id, 8, '0'));

-- -----------------------------------------------------
-- 7) Appointments
--    patient_id     -> FOREIGN KEY to patient (name and phone live there)
--    doctor_emp_id  -> FOREIGN KEY to medical_staff
--    There is no dept_id column: the department is the doctor's own
--    (employee.dept_id), so the two can never disagree.
--    UNIQUE stops two patients booking the same doctor, date and time.
--    status ON_HOLD: the doctor was kicked and every doctor of the same
--    specialty was full. doctor_emp_id then keeps the last doctor (that gives
--    the specialty), and the website books it as soon as a doctor is free.
-- -----------------------------------------------------
CREATE TABLE appointment (
    appointment_id INT AUTO_INCREMENT PRIMARY KEY,
    patient_id     INT NOT NULL,
    doctor_emp_id  INT NOT NULL,
    appt_date      DATE NOT NULL,
    appt_time      TIME NOT NULL,
    status         ENUM('BOOKED', 'ON_HOLD') NOT NULL DEFAULT 'BOOKED',
    created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (doctor_emp_id, appt_date, appt_time),
    INDEX idx_appt_patient (patient_id),
    INDEX idx_appt_status  (status),
    FOREIGN KEY (patient_id)    REFERENCES patient(patient_id),
    FOREIGN KEY (doctor_emp_id) REFERENCES medical_staff(emp_id)
);

-- A few sample outpatients and appointments so the doctors' dashboards aren't empty.
-- Appointments are Sunday to Thursday, so each sample date is moved off Friday/Saturday.
INSERT INTO patient (full_name, patient_type, phone) VALUES
    ('Mohammed Al-Harbi', 'OUTPATIENT', '0551234567'),
    ('Sara Al-Qahtani',   'OUTPATIENT', '0559876543'),
    ('Fahad Al-Zahrani',  'OUTPATIENT', '0503456789'),
    ('Noura Al-Saud',     'OUTPATIENT', '0544567890');

-- Next working day (Sun-Thu) that is at least n days from today
-- DAYOFWEEK: 1 = Sunday ... 6 = Friday, 7 = Saturday
SET @d1 = CURDATE() + INTERVAL 1 DAY;
SET @d1 = @d1 + INTERVAL (CASE DAYOFWEEK(@d1) WHEN 6 THEN 2 WHEN 7 THEN 1 ELSE 0 END) DAY;
SET @d2 = @d1 + INTERVAL 1 DAY;
SET @d2 = @d2 + INTERVAL (CASE DAYOFWEEK(@d2) WHEN 6 THEN 2 WHEN 7 THEN 1 ELSE 0 END) DAY;
SET @d3 = @d2 + INTERVAL 1 DAY;
SET @d3 = @d3 + INTERVAL (CASE DAYOFWEEK(@d3) WHEN 6 THEN 2 WHEN 7 THEN 1 ELSE 0 END) DAY;

INSERT INTO appointment (patient_id, doctor_emp_id, appt_date, appt_time)
SELECT p.patient_id, 731, @d1, '09:00:00' FROM patient p WHERE p.full_name = 'Mohammed Al-Harbi'
UNION ALL
SELECT p.patient_id, 731, @d2, '10:30:00' FROM patient p WHERE p.full_name = 'Sara Al-Qahtani'
UNION ALL
SELECT p.patient_id, 721, @d1, '08:30:00' FROM patient p WHERE p.full_name = 'Fahad Al-Zahrani'
UNION ALL
SELECT p.patient_id, 741, @d3, '11:00:00' FROM patient p WHERE p.full_name = 'Noura Al-Saud';

-- -----------------------------------------------------
-- 8) Activity log: who logged in, who booked what
-- -----------------------------------------------------
CREATE TABLE activity_log (
    log_id     INT AUTO_INCREMENT PRIMARY KEY,
    event_type VARCHAR(20)  NOT NULL,       -- LOGIN, LOGIN_FAILED, LOGOUT, PASSWORD, APPOINTMENT, REBOOKED, VISIT, HIRE, KICK, ADMIT, DISCHARGE
    emp_id     INT          NULL,           -- the employee, if an employee did it
    actor_name VARCHAR(120) NOT NULL,       -- who did it (employee or patient/visitor name)
    details    VARCHAR(255) NULL,
    ip_address VARCHAR(45)  NULL,
    created_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_log_time (created_at),
    FOREIGN KEY (emp_id) REFERENCES employee(emp_id) ON DELETE SET NULL
);

-- -----------------------------------------------------
-- 9) A MySQL user just for the website, allowed to use hospital_db only
--    (change this password before any non-local deployment and set DB_PASSWORD)
-- -----------------------------------------------------
CREATE USER IF NOT EXISTS 'hospital'@'localhost' IDENTIFIED BY 'Hospital#2026';
GRANT ALL PRIVILEGES ON hospital_db.* TO 'hospital'@'localhost';
