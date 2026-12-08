-- Simpo.ai Field Dispatch Router - Fictional Seed Data
-- Note: All technicians, ZIP centroids, and coordinates below are synthetic mock test data
-- for an Austin, TX appliance repair scenario. Synthetic Haversine distances are NOT real-world driving distances.

PRAGMA foreign_keys = ON;

INSERT OR IGNORE INTO zip_centroids (zip_code, city, state, latitude, longitude, is_mock, notes) VALUES
    ('78701', 'Austin (Downtown)', 'TX', 30.2711, -97.7437, 1, 'Mock centroid for Haversine proximity only; not real-world road distance.'),
    ('78702', 'Austin (East Austin)', 'TX', 30.2638, -97.7166, 1, 'Mock centroid for Haversine proximity only; not real-world road distance.'),
    ('78703', 'Austin (Clarksville)', 'TX', 30.2906, -97.7647, 1, 'Mock centroid for Haversine proximity only; not real-world road distance.'),
    ('78704', 'Austin (South Congress)', 'TX', 30.2414, -97.7654, 1, 'Mock centroid for Haversine proximity only; not real-world road distance.'),
    ('78705', 'Austin (University)', 'TX', 30.2935, -97.7403, 1, 'Mock centroid for Haversine proximity only; not real-world road distance.'),
    ('78717', 'Austin (Far North)', 'TX', 30.4870, -97.7640, 1, 'Mock centroid for Haversine proximity only; not real-world road distance.'),
    ('78723', 'Austin (Mueller)', 'TX', 30.3046, -97.6941, 1, 'Mock centroid for Haversine proximity only; not real-world road distance.'),
    ('78745', 'Austin (South Austin)', 'TX', 30.2072, -97.7950, 1, 'Mock centroid for Haversine proximity only; not real-world road distance.'),
    ('78746', 'Austin (Westlake)', 'TX', 30.2981, -97.8131, 1, 'Mock centroid for Haversine proximity only; not real-world road distance.'),
    ('78750', 'Austin (Northwest)', 'TX', 30.4310, -97.7960, 1, 'Mock centroid for Haversine proximity only; not real-world road distance.'),
    ('78751', 'Austin (Hyde Park)', 'TX', 30.3106, -97.7243, 1, 'Mock centroid for Haversine proximity only; not real-world road distance.'),
    ('78758', 'Austin (Domain)', 'TX', 30.3867, -97.7077, 1, 'Mock centroid for Haversine proximity only; not real-world road distance.');

INSERT OR IGNORE INTO technicians (id, name, home_zip, active) VALUES
    (1, 'Maya Lin', '78701', 1),
    (2, 'Carlos Mendez', '78704', 1),
    (3, 'Priya Patel', '78701', 1),
    (4, 'Jordan Brooks', '78751', 1),
    (5, 'Elena Rostova', '78723', 1),
    (6, 'Marcus Vance', '78758', 1),
    (7, 'Hannah Kim', '78746', 1),
    (8, 'Devon Brooks', '78745', 1),
    (9, 'Sofia Morales', '78750', 1),
    (10, 'Liam O''Connor', '78717', 1);

INSERT OR IGNORE INTO technician_skills (technician_id, skill) VALUES
    (1, 'refrigeration'),
    (1, 'dishwasher'),
    (2, 'refrigeration'),
    (2, 'laundry'),
    (2, 'microwave'),
    (3, 'dishwasher'),
    (3, 'cooking_oven'),
    (4, 'laundry'),
    (4, 'cooking_oven'),
    (4, 'microwave'),
    (5, 'refrigeration'),
    (5, 'hvac_heat_pump'),
    (6, 'laundry'),
    (6, 'dishwasher'),
    (7, 'cooking_oven'),
    (7, 'microwave'),
    (7, 'dishwasher'),
    (8, 'refrigeration'),
    (8, 'cooking_oven'),
    (9, 'hvac_heat_pump'),
    (9, 'microwave'),
    (10, 'laundry'),
    (10, 'refrigeration');

-- Availability windows (0 = Monday .. 6 = Sunday)
-- Tech 1 (Maya Lin): Mon-Fri 08:00-17:00
INSERT OR IGNORE INTO technician_availability (technician_id, day_of_week, start_time, end_time) VALUES
    (1, 0, '08:00', '17:00'),
    (1, 1, '08:00', '17:00'),
    (1, 2, '08:00', '17:00'),
    (1, 3, '08:00', '17:00'),
    (1, 4, '08:00', '17:00'),
-- Tech 2 (Carlos Mendez): Mon-Fri 08:00-17:00
    (2, 0, '08:00', '17:00'),
    (2, 1, '08:00', '17:00'),
    (2, 2, '08:00', '17:00'),
    (2, 3, '08:00', '17:00'),
    (2, 4, '08:00', '17:00'),
-- Tech 3 (Priya Patel): Mon-Fri 08:00-17:00
    (3, 0, '08:00', '17:00'),
    (3, 1, '08:00', '17:00'),
    (3, 2, '08:00', '17:00'),
    (3, 3, '08:00', '17:00'),
    (3, 4, '08:00', '17:00'),
-- Tech 4 (Jordan Brooks): Tue-Sat 08:00-17:00
    (4, 1, '08:00', '17:00'),
    (4, 2, '08:00', '17:00'),
    (4, 3, '08:00', '17:00'),
    (4, 4, '08:00', '17:00'),
    (4, 5, '08:00', '17:00'),
-- Tech 5 (Elena Rostova): Mon-Fri 08:00-16:00
    (5, 0, '08:00', '16:00'),
    (5, 1, '08:00', '16:00'),
    (5, 2, '08:00', '16:00'),
    (5, 3, '08:00', '16:00'),
    (5, 4, '08:00', '16:00'),
-- Tech 6 (Marcus Vance): Mon-Fri 09:00-18:00
    (6, 0, '09:00', '18:00'),
    (6, 1, '09:00', '18:00'),
    (6, 2, '09:00', '18:00'),
    (6, 3, '09:00', '18:00'),
    (6, 4, '09:00', '18:00'),
-- Tech 7 (Hannah Kim): Mon-Thu 08:00-18:00
    (7, 0, '08:00', '18:00'),
    (7, 1, '08:00', '18:00'),
    (7, 2, '08:00', '18:00'),
    (7, 3, '08:00', '18:00'),
-- Tech 8 (Devon Brooks): Wed-Sun 08:00-17:00
    (8, 2, '08:00', '17:00'),
    (8, 3, '08:00', '17:00'),
    (8, 4, '08:00', '17:00'),
    (8, 5, '08:00', '17:00'),
    (8, 6, '08:00', '17:00'),
-- Tech 9 (Sofia Morales): Mon-Fri 07:30-16:30
    (9, 0, '07:30', '16:30'),
    (9, 1, '07:30', '16:30'),
    (9, 2, '07:30', '16:30'),
    (9, 3, '07:30', '16:30'),
    (9, 4, '07:30', '16:30'),
-- Tech 10 (Liam O'Connor): Mon-Fri 08:00-17:00
    (10, 0, '08:00', '17:00'),
    (10, 1, '08:00', '17:00'),
    (10, 2, '08:00', '17:00'),
    (10, 3, '08:00', '17:00'),
    (10, 4, '08:00', '17:00');
