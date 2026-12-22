package com.jobsanthai.controller;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.jobsanthai.dto.ChatMessageRequest;
import com.jobsanthai.dto.RegisterRequest;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

import static org.junit.jupiter.api.Assertions.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
class JobControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ObjectMapper objectMapper;

    @Test
    void returnsTop5SuggestedJobsScoredCorrectly() throws Exception {
        RegisterRequest reg = new RegisterRequest();
        reg.setName("Arun");
        reg.setEmail("arun.jobs@example.com");
        reg.setPassword("pass123");
        reg.setPreferredLanguage("en");

        MvcResult regRes = mockMvc.perform(post("/api/auth/register")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(objectMapper.writeValueAsString(reg)))
                .andExpect(status().isCreated())
                .andReturn();

        String token = objectMapper.readTree(regRes.getResponse().getContentAsString()).get("token").asText();

        MvcResult startRes = mockMvc.perform(post("/api/chat/start")
                        .header("Authorization", "Bearer " + token)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"language\":\"en\"}"))
                .andExpect(status().isOk())
                .andReturn();

        long sessionId = objectMapper.readTree(startRes.getResponse().getContentAsString()).get("sessionId").asLong();

        for (String ans : new String[]{"Flutter Developer", "Trichy", "Flutter, Dart, REST API", "Fresher", "full-time", "16000"}) {
            ChatMessageRequest req = new ChatMessageRequest();
            req.setSessionId(sessionId);
            req.setMessage(ans);
            req.setLanguage("en");
            mockMvc.perform(post("/api/chat/message")
                            .header("Authorization", "Bearer " + token)
                            .contentType(MediaType.APPLICATION_JSON)
                            .content(objectMapper.writeValueAsString(req)))
                    .andExpect(status().isOk());
        }

        MvcResult jobsRes = mockMvc.perform(get("/api/jobs/suggested")
                        .header("Authorization", "Bearer " + token))
                .andExpect(status().isOk())
                .andReturn();

        JsonNode jobs = objectMapper.readTree(jobsRes.getResponse().getContentAsString());
        assertEquals(5, jobs.size());
        assertEquals("Junior Flutter Developer", jobs.get(0).get("title").asText());
        assertTrue(jobs.get(0).get("matchScore").asInt() >= 80);
        assertFalse(jobs.get(0).get("matchReason").asText().isBlank());
    }

    @Test
    void doesNotPadWithUnrelatedJobsWhenNoMatchesExist() throws Exception {
        RegisterRequest reg = new RegisterRequest();
        reg.setName("Meena");
        reg.setEmail("meena.nomatch@example.com");
        reg.setPassword("pass123");
        reg.setPreferredLanguage("en");

        MvcResult regRes = mockMvc.perform(post("/api/auth/register")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(objectMapper.writeValueAsString(reg)))
                .andExpect(status().isCreated())
                .andReturn();

        String token = objectMapper.readTree(regRes.getResponse().getContentAsString()).get("token").asText();

        MvcResult startRes = mockMvc.perform(post("/api/chat/start")
                        .header("Authorization", "Bearer " + token)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"language\":\"en\"}"))
                .andExpect(status().isOk())
                .andReturn();

        long sessionId = objectMapper.readTree(startRes.getResponse().getContentAsString()).get("sessionId").asLong();

        for (String ans : new String[]{"Astronaut", "Ooty", "Spacewalk", "5 years", "part-time", "90000"}) {
            ChatMessageRequest req = new ChatMessageRequest();
            req.setSessionId(sessionId);
            req.setMessage(ans);
            req.setLanguage("en");
            mockMvc.perform(post("/api/chat/message")
                            .header("Authorization", "Bearer " + token)
                            .contentType(MediaType.APPLICATION_JSON)
                            .content(objectMapper.writeValueAsString(req)))
                    .andExpect(status().isOk());
        }

        MvcResult jobsRes = mockMvc.perform(get("/api/jobs/suggested")
                        .header("Authorization", "Bearer " + token))
                .andExpect(status().isOk())
                .andReturn();

        JsonNode jobs = objectMapper.readTree(jobsRes.getResponse().getContentAsString());
        assertEquals(0, jobs.size());
    }
}
