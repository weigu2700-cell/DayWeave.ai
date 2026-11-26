
export interface PublicUser  {
  id: string,
  username: string,
  email: string
}

export interface UserResponse {
  accessToken: string,
  expiresAt: string,
  publicUser: PublicUser
}