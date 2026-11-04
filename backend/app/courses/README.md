# Courses module

## Ownership and access

- `courses.owner_user_id` points to the local `users.id` profile associated with the verified Keycloak `sub`.
- The API assigns the creator as owner. Request bodies cannot select an owner or role.
- Teachers can list and manage only courses they own. Admins can list and manage all courses.
- Students can list and read only courses present in their existing enrollment records. This module does not create or delete enrollments.
- A course created by an admin is owned by that admin. Teachers cannot manage that course unless a future, separately approved ownership-transfer feature is added; no transfer endpoint exists in this milestone.
- Ownership is nullable only to preserve legacy courses that have no trustworthy owner mapping. The API always assigns an owner to newly created courses; legacy unowned courses are admin-only.

## Endpoints

- `POST /api/v1/courses`
- `GET /api/v1/courses/managed`
- `GET /api/v1/courses/enrolled`
- `GET /api/v1/courses/{course_id}`
- `PATCH /api/v1/courses/{course_id}`

Unenrolled students and non-owning teachers receive the same `404` response as for an unknown course ID.
