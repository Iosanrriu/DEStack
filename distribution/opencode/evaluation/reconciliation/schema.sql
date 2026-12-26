CREATE TABLE accepted_inputs(program_id TEXT, cycle_id TEXT, role TEXT, delivery_id TEXT);
CREATE TABLE expected_population(program_id TEXT, cycle_id TEXT, person_id TEXT);
CREATE TABLE previous_balance(program_id TEXT, cycle_id TEXT, delivery_id TEXT, person_id TEXT, amount INTEGER);
CREATE TABLE movements(program_id TEXT, cycle_id TEXT, delivery_id TEXT, person_id TEXT, event_id TEXT, amount INTEGER);
CREATE TABLE final_balance(program_id TEXT, cycle_id TEXT, delivery_id TEXT, person_id TEXT, amount INTEGER);
