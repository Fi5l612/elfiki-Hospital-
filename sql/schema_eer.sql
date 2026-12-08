

DROP DATABASE IF EXISTS hospital_db;
CREATE DATABASE hospital_db;
USE hospital_db;

CREATE TABLE owner_investor (
    investor_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(120) NOT NULL
);

CREATE TABLE hospital (
    hospital_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(120) NOT NULL UNIQUE,
    gm_emp_id  INT NULL UNIQUE,
    gm_appointed_on DATE NULL
);

CREATE TABLE ownership (
    investor_id INT NOT NULL,
    hospital_id INT NOT NULL,
    share_pct   DECIMAL(5,2) NOT NULL CHECK (share_pct > 0 AND share_pct <= 100),
    PRIMARY KEY (investor_id, hospital_id),
    FOREIGN KEY (investor_id) REFERENCES owner_investor(investor_id) ON DELETE CASCADE,
    FOREIGN KEY (hospital_id) REFERENCES hospital(hospital_id)       ON DELETE CASCADE
);

CREATE TABLE department (
    dept_id INT AUTO_INCREMENT PRIMARY KEY,
    hospital_id INT NOT NULL,
    name VARCHAR(100) NOT NULL,
    type VARCHAR(50)  NOT NULL DEFAULT 'Clinical',
    overseer_dept_id INT NULL,
    manager_emp_id INT NULL UNIQUE,
    manager_since DATE NULL,
    UNIQUE (hospital_id, name),
    FOREIGN KEY (hospital_id) REFERENCES hospital(hospital_id),
    FOREIGN KEY (overseer_dept_id) REFERENCES department(dept_id) ON DELETE SET NULL
);

CREATE TABLE employee (
    emp_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    dept_id INT NOT NULL,
    emp_type ENUM('MEDICAL', 'NON_MEDICAL') NOT NULL,
    FOREIGN KEY (dept_id) REFERENCES department(dept_id)
);

CREATE TABLE general_manager (
    emp_id INT PRIMARY KEY,
    FOREIGN KEY (emp_id) REFERENCES employee(emp_id)
);

ALTER TABLE department ADD FOREIGN KEY (manager_emp_id) REFERENCES employee(emp_id)        ON DELETE SET NULL;
ALTER TABLE hospital ADD FOREIGN KEY (gm_emp_id) REFERENCES general_manager(emp_id) ON DELETE SET NULL;

CREATE TABLE medical_staff (
    emp_id INT PRIMARY KEY,
    specialty VARCHAR(100) NOT NULL,
    FOREIGN KEY (emp_id) REFERENCES employee(emp_id) ON DELETE CASCADE
);

CREATE TABLE non_medical_staff (
    emp_id INT PRIMARY KEY,
    job_title VARCHAR(80) NOT NULL,
    FOREIGN KEY (emp_id) REFERENCES employee(emp_id) ON DELETE CASCADE
);

CREATE TABLE medical_staff_license (
    emp_id INT NOT NULL,
    license_no VARCHAR(40) NOT NULL,
    PRIMARY KEY (emp_id, license_no),
    FOREIGN KEY (emp_id) REFERENCES medical_staff(emp_id) ON DELETE CASCADE
);

CREATE TABLE payroll (
    payroll_id INT AUTO_INCREMENT PRIMARY KEY,
    emp_id  INT NOT NULL,
    net_pay DECIMAL(12,2) NOT NULL CHECK (net_pay > 0),
    period DATE NOT NULL CHECK (DAYOFMONTH(period) = 1), -- 1st day of month
    UNIQUE (emp_id, period),
    FOREIGN KEY (emp_id) REFERENCES employee(emp_id)
);

CREATE TABLE tax_record (
    tax_id INT AUTO_INCREMENT PRIMARY KEY,
    dept_id INT NOT NULL,
    amount DECIMAL(14,2) NOT NULL CHECK (amount >= 0),
    FOREIGN KEY (dept_id) REFERENCES department(dept_id)
);

CREATE TABLE warehouse (
    warehouse_id INT AUTO_INCREMENT PRIMARY KEY,
    location     VARCHAR(120) NOT NULL
);

CREATE TABLE medication (
    med_id INT AUTO_INCREMENT PRIMARY KEY,
    name   VARCHAR(120) NOT NULL UNIQUE
);

CREATE TABLE warehouse_stock (
    warehouse_id INT NOT NULL,
    med_id       INT NOT NULL,
    quantity     INT NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    PRIMARY KEY (warehouse_id, med_id),
    FOREIGN KEY (warehouse_id) REFERENCES warehouse(warehouse_id) ON DELETE CASCADE,
    FOREIGN KEY (med_id)       REFERENCES medication(med_id)      ON DELETE CASCADE
);

CREATE TABLE pharmacy (
    pharmacy_id  INT AUTO_INCREMENT PRIMARY KEY,
    dept_id INT NOT NULL UNIQUE,
    warehouse_id INT NULL,
    FOREIGN KEY (dept_id) REFERENCES department(dept_id),
    FOREIGN KEY (warehouse_id) REFERENCES warehouse(warehouse_id) ON DELETE SET NULL
);

CREATE TABLE patient (
    patient_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    patient_type ENUM('CRITICAL', 'STABLE') NOT NULL
);

CREATE TABLE critical_patient (
    patient_id INT PRIMARY KEY,
    icu_bed VARCHAR(20) NOT NULL UNIQUE,
    FOREIGN KEY (patient_id) REFERENCES patient(patient_id) ON DELETE CASCADE
);

CREATE TABLE stable_patient (
    patient_id INT PRIMARY KEY,
    ward VARCHAR(50) NOT NULL,
    FOREIGN KEY (patient_id) REFERENCES patient(patient_id) ON DELETE CASCADE
);

CREATE TABLE visitor (
    visitor_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(120) NOT NULL
);

CREATE TABLE visit (
    patient_id  INT NOT NULL,
    visitor_id  INT NOT NULL,
    visit_time  DATETIME NOT NULL,
    approval ENUM('PENDING', 'APPROVED', 'REJECTED') NOT NULL DEFAULT 'PENDING',
    approved_by INT NULL,
    PRIMARY KEY (patient_id, visitor_id, visit_time),
    FOREIGN KEY (patient_id)  REFERENCES patient(patient_id)  ON DELETE CASCADE,
    FOREIGN KEY (visitor_id)  REFERENCES visitor(visitor_id)  ON DELETE CASCADE,
    FOREIGN KEY (approved_by) REFERENCES medical_staff(emp_id)
);

CREATE TABLE treatment (
    emp_id INT NOT NULL,
    patient_id INT NOT NULL,
    start_date DATE NOT NULL,
    PRIMARY KEY (emp_id, patient_id, start_date),
    FOREIGN KEY (emp_id)     REFERENCES medical_staff(emp_id) ON DELETE CASCADE,
    FOREIGN KEY (patient_id) REFERENCES patient(patient_id)   ON DELETE CASCADE
);

CREATE TABLE prescription (
    emp_id INT NOT NULL,
    pharmacy_id INT NOT NULL,
    PRIMARY KEY (emp_id, pharmacy_id),
    FOREIGN KEY (emp_id)      REFERENCES medical_staff(emp_id) ON DELETE CASCADE,
    FOREIGN KEY (pharmacy_id) REFERENCES pharmacy(pharmacy_id) ON DELETE CASCADE
);

CREATE TABLE dispense (
    pharmacy_id INT NOT NULL,
    patient_id INT NOT NULL,
    med_id INT NOT NULL,
    dispensed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    quantity INT NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (pharmacy_id, patient_id, med_id, dispensed_at),
    FOREIGN KEY (pharmacy_id) REFERENCES pharmacy(pharmacy_id),
    FOREIGN KEY (patient_id)  REFERENCES patient(patient_id),
    FOREIGN KEY (med_id)      REFERENCES medication(med_id)
);

#2 INDEXES

CREATE INDEX idx_visit_patient_time ON visit     (patient_id, visit_time);
CREATE INDEX idx_treatment_patient  ON treatment (patient_id, start_date);
CREATE INDEX idx_dispense_med_time  ON dispense  (med_id, dispensed_at);
CREATE INDEX idx_payroll_period     ON payroll   (period);
CREATE INDEX idx_patient_name       ON patient   (full_name);
CREATE INDEX idx_employee_name      ON employee  (full_name);


#3 TRIGGERS

DELIMITER $$

CREATE PROCEDURE sp_check_employee_type(IN p_id INT, IN p_type VARCHAR(12))
BEGIN
    IF NOT EXISTS (SELECT 1 FROM employee WHERE emp_id = p_id AND emp_type = p_type) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Employee type does not match this subtype table';
    END IF;
END $$

CREATE PROCEDURE sp_check_patient_type(IN p_id INT, IN p_type VARCHAR(8))
BEGIN
    IF NOT EXISTS (SELECT 1 FROM patient WHERE patient_id = p_id AND patient_type = p_type) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Patient type does not match this subtype table';
    END IF;
END $$

CREATE PROCEDURE sp_check_visit(IN p_patient INT, IN p_approval VARCHAR(10), IN p_by INT)
BEGIN
    IF (p_approval = 'PENDING') <> (p_by IS NULL) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'approved_by is required for APPROVED/REJECTED, and must be NULL for PENDING';
    ELSEIF p_approval <> 'APPROVED'
       AND EXISTS (SELECT 1 FROM patient WHERE patient_id = p_patient AND patient_type = 'CRITICAL') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Critical patient visits require medical-staff approval';
    END IF;
END $$

-- Disjoint subtype & business rule triggers
CREATE TRIGGER trg_visit_bi             BEFORE INSERT ON visit             FOR EACH ROW CALL sp_check_visit(NEW.patient_id, NEW.approval, NEW.approved_by) $$
CREATE TRIGGER trg_visit_bu             BEFORE UPDATE ON visit             FOR EACH ROW CALL sp_check_visit(NEW.patient_id, NEW.approval, NEW.approved_by) $$
CREATE TRIGGER trg_medical_staff_bi     BEFORE INSERT ON medical_staff     FOR EACH ROW CALL sp_check_employee_type(NEW.emp_id, 'MEDICAL') $$
CREATE TRIGGER trg_non_medical_staff_bi BEFORE INSERT ON non_medical_staff FOR EACH ROW CALL sp_check_employee_type(NEW.emp_id, 'NON_MEDICAL') $$
CREATE TRIGGER trg_critical_patient_bi  BEFORE INSERT ON critical_patient  FOR EACH ROW CALL sp_check_patient_type(NEW.patient_id, 'CRITICAL') $$
CREATE TRIGGER trg_stable_patient_bi    BEFORE INSERT ON stable_patient    FOR EACH ROW CALL sp_check_patient_type(NEW.patient_id, 'STABLE') $$

-- Prevent self-oversight in recursive department relationship
CREATE TRIGGER trg_department_bu BEFORE UPDATE ON department FOR EACH ROW
BEGIN
    IF NEW.overseer_dept_id = NEW.dept_id THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A department cannot oversee itself';
    END IF;
END $$

-- Block changing discriminator while a subtype row exists
CREATE TRIGGER trg_employee_bu BEFORE UPDATE ON employee FOR EACH ROW
BEGIN
    IF NEW.emp_type <> OLD.emp_type AND (EXISTS (SELECT 1 FROM medical_staff WHERE emp_id = OLD.emp_id)
                                      OR EXISTS (SELECT 1 FROM non_medical_staff WHERE emp_id = OLD.emp_id)) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Delete the subtype row before changing emp_type';
    END IF;
END $$

CREATE TRIGGER trg_patient_bu BEFORE UPDATE ON patient FOR EACH ROW
BEGIN
    IF NEW.patient_type <> OLD.patient_type AND (EXISTS (SELECT 1 FROM critical_patient WHERE patient_id = OLD.patient_id)
                                              OR EXISTS (SELECT 1 FROM stable_patient WHERE patient_id = OLD.patient_id)) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Delete the subtype row before changing patient_type';
    END IF;
END $$

CREATE TRIGGER trg_dispense_ai AFTER INSERT ON dispense FOR EACH ROW
BEGIN
    UPDATE warehouse_stock
    SET quantity = quantity - NEW.quantity
    WHERE med_id = NEW.med_id
      AND warehouse_id = (SELECT warehouse_id FROM pharmacy WHERE pharmacy_id = NEW.pharmacy_id);
    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Medication is not stocked in this pharmacy warehouse';
    END IF;
END $$

CREATE TRIGGER trg_dispense_ad AFTER DELETE ON dispense FOR EACH ROW
    UPDATE warehouse_stock
    SET quantity = quantity + OLD.quantity
    WHERE med_id = OLD.med_id
      AND warehouse_id = (SELECT warehouse_id FROM pharmacy WHERE pharmacy_id = OLD.pharmacy_id) $$

CREATE TRIGGER trg_dispense_bu BEFORE UPDATE ON dispense FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Dispense records are immutable; delete and re-insert instead';
END $$

#4 STORED PROCEDURES 

-- Hire employee + subtype + optional payroll atomically
CREATE PROCEDURE sp_hire_employee (
    IN  p_name    VARCHAR(120),
    IN  p_dept    INT,
    IN  p_type    VARCHAR(12),
    IN  p_detail  VARCHAR(100), -- specialty 
    IN  p_net_pay DECIMAL(12,2),
    IN  p_period  DATE,
    OUT p_emp_id  INT
)
BEGIN
    DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;
    START TRANSACTION;
        INSERT INTO employee (full_name, dept_id, emp_type) VALUES (p_name, p_dept, p_type);
        SET p_emp_id = LAST_INSERT_ID();

        IF p_type = 'MEDICAL' THEN
            INSERT INTO medical_staff VALUES (p_emp_id, p_detail);
        ELSE
            INSERT INTO non_medical_staff VALUES (p_emp_id, p_detail);
        END IF;

        IF p_net_pay IS NOT NULL THEN
            INSERT INTO payroll (emp_id, net_pay, period) VALUES (p_emp_id, p_net_pay, p_period);
        END IF;
    COMMIT;
END $$

-- Transfer medication stock atomically between warehouses (CHECK prevents negative stock)
CREATE PROCEDURE sp_transfer_stock (IN p_from INT, IN p_to INT, IN p_med INT, IN p_qty INT)
BEGIN
    DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;
    IF p_qty <= 0 OR p_from = p_to THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Invalid transfer request';
    END IF;

    START TRANSACTION;
        UPDATE warehouse_stock SET quantity = quantity - p_qty
        WHERE warehouse_id = p_from AND med_id = p_med;

        IF ROW_COUNT() = 0 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Source warehouse has no stock of this medication';
        END IF;

        INSERT INTO warehouse_stock VALUES (p_to, p_med, p_qty)
            ON DUPLICATE KEY UPDATE quantity = quantity + p_qty;
    COMMIT;
END $$

-- Test helper: executes a statement expected to fail, rolls back, and prints pass/fail
CREATE PROCEDURE sp_expect_error (IN p_label VARCHAR(100), IN p_sql TEXT)
BEGIN
    DECLARE v_msg TEXT DEFAULT NULL;
    DECLARE CONTINUE HANDLER FOR SQLEXCEPTION GET DIAGNOSTICS CONDITION 1 v_msg = MESSAGE_TEXT;
    START TRANSACTION;
        SET @test_sql = p_sql;
        PREPARE test_stmt FROM @test_sql;
        IF v_msg IS NULL THEN
            EXECUTE test_stmt;
            DEALLOCATE PREPARE test_stmt;
        END IF;
    ROLLBACK;
    SELECT p_label AS rule_tested, IFNULL(CONCAT('OK - rejected: ', v_msg), 'FAIL - accepted') AS result;
END $$

DELIMITER ;

#5) VIEWS

CREATE OR REPLACE VIEW v_org_chart AS
SELECT h.name AS hospital,
       d.name AS department,
       d.type,
       o.name AS overseen_by,
       m.full_name AS manager,
       COUNT(e.emp_id) AS employees
FROM hospital h
JOIN department d           ON d.hospital_id = h.hospital_id
LEFT JOIN department o      ON o.dept_id = d.overseer_dept_id
LEFT JOIN employee m        ON m.emp_id = d.manager_emp_id
LEFT JOIN employee e        ON e.dept_id = d.dept_id
GROUP BY d.dept_id, h.name, d.name, d.type, o.name, m.full_name;

CREATE OR REPLACE VIEW v_patient_overview AS
SELECT p.patient_id,
       p.full_name,
       p.patient_type,
       c.icu_bed,
       s.ward
FROM patient p
LEFT JOIN critical_patient c ON c.patient_id = p.patient_id
LEFT JOIN stable_patient   s ON s.patient_id = p.patient_id;

CREATE OR REPLACE VIEW v_pharmacy_inventory AS
SELECT ph.pharmacy_id,
       d.name AS department,
       w.location AS warehouse,
       m.name AS medication,
       COALESCE(ws.quantity, 0) AS stock
FROM pharmacy ph
JOIN department d            ON d.dept_id = ph.dept_id
LEFT JOIN warehouse w        ON w.warehouse_id = ph.warehouse_id
LEFT JOIN warehouse_stock ws ON ws.warehouse_id = w.warehouse_id
LEFT JOIN medication m       ON m.med_id = ws.med_id;

CREATE OR REPLACE VIEW v_department_finances AS
SELECT d.dept_id,
       d.name AS department,
       COALESCE((SELECT SUM(p.net_pay) FROM payroll p JOIN employee e ON e.emp_id = p.emp_id WHERE e.dept_id = d.dept_id), 0) AS total_payroll,
       COALESCE((SELECT SUM(t.amount)  FROM tax_record t WHERE t.dept_id = d.dept_id), 0) AS total_tax
FROM department d;

#6 SAMPLE DATA 

INSERT INTO owner_investor VALUES
    (1, 'Abdullah Al-Rashid'),
    (2, 'Sara Holding Company'),
    (3, 'Gulf Care Investments');

INSERT INTO hospital (hospital_id, name) VALUES
    (1, 'Al Noor General Hospital'),
    (2, 'Al-Nakheel Medical Center');

INSERT INTO ownership VALUES
    (1, 1, 60.00),
    (2, 1, 40.00),
    (3, 2, 100.00);

INSERT INTO department (dept_id, hospital_id, name, type, overseer_dept_id) VALUES
    (4, 1, 'Administration', 'Administration', NULL),
    (1, 1, 'Emergency',      'Clinical',       4),
    (2, 1, 'Pharmacy',       'Support',        4),
    (3, 1, 'Intensive Care', 'Clinical',       1),
    (5, 2, 'Outpatients',    'Clinical',       NULL);

INSERT INTO employee VALUES
    (1, 'Dr. Omar Hassan',  1, 'MEDICAL'),
    (2, 'Dr. Layla Nasser', 3, 'MEDICAL'),
    (3, 'Khalid Saleh',     2, 'NON_MEDICAL'),
    (4, 'Noura Ali',        4, 'NON_MEDICAL'),
    (5, 'Dr. Yousef Karim', 5, 'MEDICAL'),
    (6, 'Amal Rahman',      5, 'NON_MEDICAL');

INSERT INTO medical_staff VALUES
    (1, 'Emergency Medicine'),
    (2, 'Critical Care'),
    (5, 'Family Medicine');

INSERT INTO non_medical_staff VALUES
    (3, 'Pharmacy Operations Manager'),
    (4, 'HR Manager'),
    (6, 'Hospital Director');

INSERT INTO medical_staff_license VALUES
    (1, 'MED-1001'), (1, 'ACLS-3301'), (2, 'MED-2001'), (5, 'MED-5001');

-- Assign department managers & hospital general managers
INSERT INTO general_manager VALUES (4), (6);
UPDATE department SET manager_emp_id = 4, manager_since = '2022-05-01' WHERE dept_id = 4;
UPDATE department SET manager_emp_id = 1, manager_since = '2024-01-15' WHERE dept_id = 1;
UPDATE department SET manager_emp_id = 3, manager_since = '2023-06-01' WHERE dept_id = 2;
UPDATE department SET manager_emp_id = 2, manager_since = '2024-04-10' WHERE dept_id = 3;
UPDATE department SET manager_emp_id = 5, manager_since = '2025-02-01' WHERE dept_id = 5;
UPDATE hospital   SET gm_emp_id = 4, gm_appointed_on = '2022-05-01'    WHERE hospital_id = 1;
UPDATE hospital   SET gm_emp_id = 6, gm_appointed_on = '2025-01-10'    WHERE hospital_id = 2;

INSERT INTO payroll VALUES
    (1, 1, 18000.00, '2026-10-01'), (2, 2, 21000.00, '2026-10-01'),
    (3, 3,  9000.00, '2026-10-01'), (4, 4, 11000.00, '2026-10-01'),
    (5, 1, 18000.00, '2026-11-01');

INSERT INTO tax_record VALUES
    (1, 1, 125000.00), (2, 2, 40000.00), (3, 5, 30500.75);

INSERT INTO warehouse VALUES
    (1, 'Riyadh - North Distribution Center'),
    (2, 'Riyadh - South Distribution Center');

INSERT INTO medication VALUES
    (1, 'Paracetamol 500mg'), (2, 'Amoxicillin 250mg'),
    (3, 'Morphine 10mg'),     (4, 'Heparin 5000 IU');

INSERT INTO warehouse_stock VALUES
    (1, 1, 500), (1, 2, 300), (1, 3, 50), (2, 1, 200), (2, 4, 120);

INSERT INTO pharmacy VALUES (1, 2, 1), (2, 5, 2);

INSERT INTO patient VALUES
    (1, 'Mohammed Al-Salem', 'CRITICAL'),
    (2, 'Huda Al-Otaibi',    'STABLE'),
    (3, 'Faisal Al-Dosari',  'STABLE'),
    (4, 'Saad Al-Mutairi',   'CRITICAL');

INSERT INTO critical_patient VALUES (1, 'ICU-01'), (4, 'ICU-02');
INSERT INTO stable_patient   VALUES (2, 'Ward A-12'), (3, 'Ward B-07');

INSERT INTO visitor VALUES
    (1, 'Salem Al-Salem'), (2, 'Mona Al-Otaibi'), (3, 'Lama Al-Dosari');

INSERT INTO visit VALUES
    (1, 1, '2026-11-05 18:00:00', 'APPROVED', 2),
    (4, 3, '2026-11-07 17:00:00', 'APPROVED', 1),
    (2, 2, '2026-11-06 11:30:00', 'PENDING',  NULL),
    (3, 3, '2026-11-07 12:00:00', 'PENDING',  NULL);

INSERT INTO treatment VALUES
    (1, 2, '2026-11-02'), (2, 1, '2026-11-01'), (2, 4, '2026-11-03');

INSERT INTO prescription VALUES (1, 1), (2, 1), (5, 2);

INSERT INTO dispense VALUES
    (1, 2, 2, '2026-11-05 09:00:00', 20),
    (1, 1, 3, '2026-11-05 10:00:00',  5),
    (2, 3, 1, '2026-11-10 14:00:00', 10);


#7 DEMOS & AUTOMATED TESTS 

-- A) Transactional procedures
CALL sp_hire_employee('Nurse Hana Saeed', 1, 'MEDICAL', 'Nursing', 7500.00, '2026-11-01', @new_emp);
CALL sp_transfer_stock(1, 2, 1, 25);

-- B) SAVEPOINT 
START TRANSACTION;
    INSERT INTO visitor (name) VALUES ('Tariq Al-Harbi');
    SAVEPOINT sp1;
    UPDATE payroll SET net_pay = net_pay + 1000 WHERE payroll_id = 1;
    ROLLBACK TO SAVEPOINT sp1;
COMMIT;

-- C) CASCADE demo
START TRANSACTION;
    INSERT INTO patient (full_name, patient_type) VALUES ('Cascade Test', 'CRITICAL');
    SET @p = LAST_INSERT_ID();
    INSERT INTO critical_patient VALUES (@p, 'ICU-99');
    INSERT INTO visit VALUES (@p, 1, '2026-11-20 18:00:00', 'APPROVED', 2);
    INSERT INTO treatment VALUES (2, @p, '2026-11-20');
    DELETE FROM patient WHERE patient_id = @p;
    SELECT (SELECT COUNT(*) FROM critical_patient WHERE patient_id = @p)
         + (SELECT COUNT(*) FROM visit            WHERE patient_id = @p)
         + (SELECT COUNT(*) FROM treatment        WHERE patient_id = @p) AS rows_left_after_cascade;
ROLLBACK;

-- D) Automated Trigger
CALL sp_expect_error('Unapproved critical visit',          'INSERT INTO visit (patient_id, visitor_id, visit_time) VALUES (1, 2, NOW())');
CALL sp_expect_error('Un-approving a critical visit',      'UPDATE visit SET approval = ''PENDING'', approved_by = NULL WHERE patient_id = 1');
CALL sp_expect_error('Non-medical approver',               'INSERT INTO visit VALUES (1, 2, NOW(), ''APPROVED'', 3)');
CALL sp_expect_error('Deleting an approver (RESTRICT)',    'DELETE FROM medical_staff WHERE emp_id = 2');
CALL sp_expect_error('Wrong employee subtype (Disjoint)',  'INSERT INTO medical_staff VALUES (3, ''Pharmacy'')');
CALL sp_expect_error('Over-dispensing medication',         'INSERT INTO dispense (pharmacy_id, patient_id, med_id, quantity) VALUES (1, 2, 3, 1000)');
CALL sp_expect_error('Self-oversight in department',       'UPDATE department SET overseer_dept_id = dept_id WHERE dept_id = 1');
CALL sp_expect_error('Deleting hospital with depts',       'DELETE FROM hospital WHERE hospital_id = 1');

-- E) Views
SELECT * FROM v_org_chart;
SELECT * FROM v_patient_overview;
SELECT * FROM v_pharmacy_inventory;
SELECT * FROM v_department_finances;
