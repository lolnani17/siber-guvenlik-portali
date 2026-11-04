# Courses module

## Ownership and access

- `courses.owner_user_id` points to the local `users.id` profile associated with the verified Keycloak `sub`.
- The API assigns the creator as owner. Request bodies cannot select an owner or role.
- Teachers can list and manage only courses they own. Admins can list and manage all courses.
- Students can list and read only courses present in their enrollment records. They cannot manage enrollments.
- A course created by an admin is owned by that admin. Teachers cannot manage that course unless a future, separately approved ownership-transfer feature is added; no transfer endpoint exists in this milestone.
- Ownership is nullable only to preserve legacy courses that have no trustworthy owner mapping. The API always assigns an owner to newly created courses; legacy unowned courses are admin-only.

## Endpoints

- `POST /api/v1/courses`
- `GET /api/v1/courses/managed`
- `GET /api/v1/courses/enrolled`
- `GET /api/v1/courses/{course_id}`
- `PATCH /api/v1/courses/{course_id}`
- `POST /api/v1/courses/{course_id}/enrollments`
- `GET /api/v1/courses/{course_id}/enrollments`
- `DELETE /api/v1/courses/{course_id}/enrollments/{student_user_id}`

Enrollment management reuses the existing enrollment table and unique
`(user_id, course_id)` constraint. The server verifies target profile ownership
through its Keycloak subject and checks the current enabled state and effective
`student` realm role using the read-only Keycloak service client. See the root
README for the least-privilege client setup.

Unenrolled students and non-owning teachers receive the same `404` response as for an unknown course ID.
